import os, secrets
from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .db import Base, engine, get_db
from . import models
from .processor import process_message

Base.metadata.create_all(bind=engine)
app = FastAPI(title="FIBA Statistics Cloud API", version="0.1.0")
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["GET", "POST"], allow_headers=["*"])
AGENT_API_KEY = os.getenv("AGENT_API_KEY", "")

class IngestBody(BaseModel):
    message: dict
    matchId: str | None = None
    receivedAtUtc: str | None = None
    agentId: str | None = None

@app.get("/health")
def health():
    return {"ok": True, "service": "fiba-statistics-cloud-api", "version": "0.1.0"}

@app.post("/api/v1/ingest")
def ingest(body: IngestBody, x_agent_api_key: str | None = Header(default=None), db: Session = Depends(get_db)):
    if not AGENT_API_KEY or not x_agent_api_key or not secrets.compare_digest(x_agent_api_key, AGENT_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid agent credentials")
    try:
        result = process_message(db, body.message, body.matchId)
        db.commit()
        return {"accepted": True, **result}
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=f"Feed processing failed: {type(exc).__name__}: {exc}")

@app.get("/api/v1/dashboard")
def dashboard(db: Session = Depends(get_db)):
    return {
        "tournaments": db.scalar(select(func.count()).select_from(models.Tournament)) or 0,
        "matches": db.scalar(select(func.count()).select_from(models.Match)) or 0,
        "teams": db.scalar(select(func.count()).select_from(models.Team)) or 0,
        "players": db.scalar(select(func.count()).select_from(models.Player)) or 0,
        "officials": db.scalar(select(func.count()).select_from(models.MatchOfficial)) or 0,
        "rawMessages": db.scalar(select(func.count()).select_from(models.RawFeedMessage)) or 0,
        "activeMatches": db.scalar(select(func.count()).select_from(models.Match).where(models.Match.match_status.in_(["LIVE", "IN_PROGRESS"]))) or 0,
    }

@app.get("/api/v1/matches")
def matches(db: Session = Depends(get_db)):
    rows = db.scalars(select(models.Match).order_by(models.Match.updated_at.desc()).limit(100)).all()
    teams = {t.fiba_id: t.name for t in db.scalars(select(models.Team)).all()}
    return [{"matchId": r.fiba_id, "matchNumber": r.match_number, "matchName": r.match_name,
        "status": r.match_status, "homeTeamId": r.home_team_fiba_id, "awayTeamId": r.away_team_fiba_id,
        "homeTeam": teams.get(r.home_team_fiba_id), "awayTeam": teams.get(r.away_team_fiba_id),
        "homeScore": r.home_score, "awayScore": r.away_score, "clock": r.clock, "period": r.period,
        "tournamentId": r.tournament_fiba_id, "venue": r.venue_name} for r in rows]

@app.get("/api/v1/matches/{match_id}")
def match_detail(match_id: str, db: Session = Depends(get_db)):
    m = db.scalar(select(models.Match).where(models.Match.fiba_id == match_id))
    if not m: raise HTTPException(status_code=404, detail="Match not found")
    teams = {t.fiba_id: t for t in db.scalars(select(models.Team)).all()}
    rosters = db.scalars(select(models.MatchRoster).where(models.MatchRoster.match_fiba_id == match_id)).all()
    players = {p.fiba_id: p for p in db.scalars(select(models.Player)).all()}
    officials = db.scalars(select(models.MatchOfficial).where(models.MatchOfficial.match_fiba_id == match_id)).all()
    stats = db.scalars(select(models.PlayerMatchStat).where(models.PlayerMatchStat.match_fiba_id == match_id)).all()
    stat_map = {s.player_fiba_id: s for s in stats}
    roster_data = []
    for r in rosters:
        p = players.get(r.player_fiba_id); t = teams.get(r.team_fiba_id); s = stat_map.get(r.player_fiba_id)
        roster_data.append({"playerId": r.player_fiba_id, "name": " ".join(x for x in [p.first_name, p.family_name] if x) if p else None,
            "teamId": r.team_fiba_id, "team": t.name if t else None, "shirtNumber": r.shirt_number,
            "position": r.position, "starter": r.starter, "active": r.active, "captain": r.captain,
            "points": s.points if s else 0, "twoMade": s.two_made if s else 0,
            "twoPointsScore": (s.two_made * 2) if s else 0,
            "threeMade": s.three_made if s else 0, "threePointsScore": (s.three_made * 3) if s else 0,
            "ftMade": s.ft_made if s else 0, "rebounds": s.rebounds if s else 0, "assists": s.assists if s else 0,
            "steals": s.steals if s else 0, "blocks": s.blocks if s else 0})
    return {"matchId": m.fiba_id, "matchNumber": m.match_number, "status": m.match_status,
        "home": {"teamId": m.home_team_fiba_id, "name": teams[m.home_team_fiba_id].name if m.home_team_fiba_id in teams else None, "score": m.home_score},
        "away": {"teamId": m.away_team_fiba_id, "name": teams[m.away_team_fiba_id].name if m.away_team_fiba_id in teams else None, "score": m.away_score},
        "period": m.period, "clock": m.clock, "roster": roster_data,
        "startingFive": [p for p in roster_data if p["starter"]],
        "topScorers": sorted(roster_data, key=lambda x: x["points"], reverse=True),
        "officials": [{"role": o.role, "name": o.display_name, "personId": o.person_fiba_id, "nationality": o.nationality} for o in officials]}

@app.get("/api/v1/standings")
def standings(db: Session = Depends(get_db)):
    rows = db.scalars(select(models.StandingsSnapshot).order_by(models.StandingsSnapshot.message_hash.desc(), models.StandingsSnapshot.position.asc())).all()
    return [{"competitorId": r.competitor_fiba_id, "teamName": r.team_name, "position": r.position,
        "played": r.played, "won": r.won, "lost": r.lost, "standingPoints": r.standing_points,
        "raw": r.raw} for r in rows]

@app.get("/api/v1/matches/{match_id}/top-scorers.json")
def top_scorers_export(match_id: str, db: Session = Depends(get_db)):
    detail = match_detail(match_id, db)
    scorers = sorted(detail["topScorers"], key=lambda x: x["points"], reverse=True)
    return {"matchId": match_id, "topScorers": scorers}

@app.get("/api/v1/matches/{match_id}/player-stats.json")
def player_stats_export(match_id: str, db: Session = Depends(get_db)):
    detail = match_detail(match_id, db)
    return {"matchId": match_id, "players": detail["roster"]}

@app.get("/api/v1/matches/{match_id}/match-summary.json")
def match_summary_export(match_id: str, db: Session = Depends(get_db)):
    detail = match_detail(match_id, db)
    return {"matchId": match_id, "matchNumber": detail["matchNumber"], "status": detail["status"],
        "home": detail["home"], "away": detail["away"], "period": detail["period"],
        "clock": detail["clock"], "officials": detail["officials"]}

@app.get("/api/v1/matches/{match_id}/team-stats.json")
def team_stats_export(match_id: str, db: Session = Depends(get_db)):
    detail = match_detail(match_id, db)
    return {"matchId": match_id, "home": detail["home"], "away": detail["away"]}

@app.get("/api/v1/matches/{match_id}/game-events.json")
def game_events_export(match_id: str, db: Session = Depends(get_db)):
    if not db.scalar(select(models.Match).where(models.Match.fiba_id == match_id)):
        raise HTTPException(status_code=404, detail="Match not found")
    events = db.scalars(select(models.MatchEvent).where(models.MatchEvent.match_fiba_id == match_id).order_by(models.MatchEvent.action_number.asc())).all()
    return {"matchId": match_id, "events": [{"actionNumber": e.action_number, "period": e.period,
        "clock": e.clock, "actionType": e.action_type, "subType": e.subtype,
        "side": e.side, "score1": e.score1, "score2": e.score2, "raw": e.raw} for e in events]}


def _latest_live_payload(db: Session, match_id: str, feed_type: str):
    row = db.scalar(select(models.LiveFeedSnapshot).where(
        models.LiveFeedSnapshot.match_fiba_id == match_id,
        models.LiveFeedSnapshot.feed_type == feed_type,
    ))
    return row.payload if row else None


def _pct(made, attempted):
    return round((float(made or 0) / float(attempted) * 100), 1) if attempted else 0.0


def _live_statistics_payload(db: Session, match_id: str):
    match = db.scalar(select(models.Match).where(models.Match.fiba_id == match_id))
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    teams_by_id = {t.fiba_id: t for t in db.scalars(select(models.Team)).all()}
    home_team = teams_by_id.get(match.home_team_fiba_id)
    away_team = teams_by_id.get(match.away_team_fiba_id)
    status = _latest_live_payload(db, match_id, "status") or {}
    boxscore = _latest_live_payload(db, match_id, "boxscore") or {}
    actions = _latest_live_payload(db, match_id, "playbyplay") or {}
    summary = _latest_live_payload(db, match_id, "summary") or {}
    comp_stats = _latest_live_payload(db, match_id, "competitionStatistics") or {}

    status_scores = {str(x.get("teamNumber")): x for x in status.get("scores", []) if isinstance(x, dict)}
    team_payloads = {str(x.get("teamNumber")): x for x in boxscore.get("teams", []) if isinstance(x, dict)}
    roster_rows = db.scalars(select(models.MatchRoster).where(
        models.MatchRoster.match_fiba_id == match_id
    )).all()
    players = {p.fiba_id: p for p in db.scalars(select(models.Player)).all()}
    roster_lookup = {(str(r.team_fiba_id), str(r.pno)): r for r in roster_rows}

    player_stats = []
    team_stats = []
    for team_number, team_id, team_obj in (
        (1, match.home_team_fiba_id, home_team),
        (2, match.away_team_fiba_id, away_team),
    ):
        team_feed = team_payloads.get(str(team_number), {})
        total = team_feed.get("total") or {}
        team_total = total.get("team") or {}
        score_state = status_scores.get(str(team_number), {})
        team_players = []
        for stat in total.get("players") or []:
            roster = roster_lookup.get((str(team_id), str(stat.get("pno"))))
            person = players.get(roster.player_fiba_id) if roster else None
            name = " ".join(x for x in [person.first_name, person.family_name] if x) if person else None
            row = {
                "teamNumber": team_number, "teamId": team_id,
                "team": team_obj.name if team_obj else None,
                "playerId": roster.player_fiba_id if roster else None,
                "player": name, "shirtNumber": roster.shirt_number if roster else None,
                "pno": stat.get("pno"),
                "points": stat.get("sPoints", 0),
                "twoPointers": {"made": stat.get("sTwoPointersMade", 0), "attempted": stat.get("sTwoPointersAttempted", 0), "percentage": _pct(stat.get("sTwoPointersMade"), stat.get("sTwoPointersAttempted"))},
                "threePointers": {"made": stat.get("sThreePointersMade", 0), "attempted": stat.get("sThreePointersAttempted", 0), "percentage": _pct(stat.get("sThreePointersMade"), stat.get("sThreePointersAttempted"))},
                "freeThrows": {"made": stat.get("sFreeThrowsMade", 0), "attempted": stat.get("sFreeThrowsAttempted", 0), "percentage": _pct(stat.get("sFreeThrowsMade"), stat.get("sFreeThrowsAttempted"))},
                "fieldGoals": {"made": stat.get("sFieldGoalsMade", 0), "attempted": stat.get("sFieldGoalsAttempted", 0), "percentage": _pct(stat.get("sFieldGoalsMade"), stat.get("sFieldGoalsAttempted"))},
                "rebounds": stat.get("sReboundsTotal", 0),
                "offensiveRebounds": stat.get("sReboundsOffensive", 0),
                "defensiveRebounds": stat.get("sReboundsDefensive", 0),
                "assists": stat.get("sAssists", 0), "steals": stat.get("sSteals", 0),
                "blocks": stat.get("sBlocks", 0), "turnovers": stat.get("sTurnovers", 0),
                "personalFouls": stat.get("sFoulsPersonal", 0),
                "minutes": stat.get("sMinutes", 0), "efficiency": stat.get("sEfficiency", 0),
                "plusMinus": stat.get("sPlusMinusPoints", 0),
                "raw": stat,
            }
            team_players.append(row)
            player_stats.append(row)
        team_stats.append({
            "teamNumber": team_number, "teamId": team_id,
            "team": team_obj.name if team_obj else None,
            "teamCode": team_obj.country_code if team_obj else None,
            "logoUrl": team_obj.logo_url if team_obj else None,
            "score": score_state.get("score", match.home_score if team_number == 1 else match.away_score),
            "teamFouls": score_state.get("teamFouls", score_state.get("fouls")),
            "timeoutsRemaining": score_state.get("timeoutsRemaining"),
            "fieldGoals": {"made": team_total.get("sFieldGoalsMade", 0), "attempted": team_total.get("sFieldGoalsAttempted", 0), "percentage": _pct(team_total.get("sFieldGoalsMade"), team_total.get("sFieldGoalsAttempted"))},
            "twoPointers": {"made": team_total.get("sTwoPointersMade", 0), "attempted": team_total.get("sTwoPointersAttempted", 0), "percentage": _pct(team_total.get("sTwoPointersMade"), team_total.get("sTwoPointersAttempted"))},
            "threePointers": {"made": team_total.get("sThreePointersMade", 0), "attempted": team_total.get("sThreePointersAttempted", 0), "percentage": _pct(team_total.get("sThreePointersMade"), team_total.get("sThreePointersAttempted"))},
            "freeThrows": {"made": team_total.get("sFreeThrowsMade", 0), "attempted": team_total.get("sFreeThrowsAttempted", 0), "percentage": _pct(team_total.get("sFreeThrowsMade"), team_total.get("sFreeThrowsAttempted"))},
            "rebounds": team_total.get("sReboundsTotal", team_total.get("sReboundsPersonal", 0)),
            "pointsFromTurnovers": team_total.get("sPointsFromTurnovers", 0),
            "assists": team_total.get("sAssists", 0), "steals": team_total.get("sSteals", 0),
            "blocks": team_total.get("sBlocks", 0), "turnovers": team_total.get("sTurnovers", 0),
            "raw": team_total,
            "players": team_players,
        })

    player_stats.sort(key=lambda x: (x["points"] or 0), reverse=True)
    return {
        "matchId": match_id, "matchNumber": match.match_number,
        "status": status.get("status", match.match_status),
        "period": (status.get("period") or {}).get("current", match.period),
        "periodType": (status.get("period") or {}).get("periodType"),
        "clock": status.get("clock", match.clock),
        "clockRunning": status.get("clockRunning"),
        "possession": status.get("possession"),
        "possessionArrow": status.get("possessionArrow"),
        "home": team_stats[0], "away": team_stats[1],
        "playerStats": player_stats,
        "topScorers": player_stats[:10],
        "playByPlay": (actions.get("actions") or [])[-100:],
        "summary": summary, "competitionStatistics": comp_stats,
        "source": "FIBA TV Client feed",
    }


@app.get("/api/v1/matches/{match_id}/live.json")
def live_match_output(match_id: str, db: Session = Depends(get_db)):
    data = _live_statistics_payload(db, match_id)
    return {k: data[k] for k in (
        "matchId", "matchNumber", "status", "period", "periodType", "clock",
        "clockRunning", "possession", "possessionArrow", "home", "away"
    )}


@app.get("/api/v1/matches/{match_id}/statistics.json")
def live_statistics_output(match_id: str, db: Session = Depends(get_db)):
    data = _live_statistics_payload(db, match_id)
    return {k: data[k] for k in ("matchId", "playerStats", "topScorers", "home", "away")}


@app.get("/api/v1/matches/{match_id}/outputs.json")
def live_outputs_bundle(match_id: str, db: Session = Depends(get_db)):
    return _live_statistics_payload(db, match_id)


@app.get("/api/v1/raw-feeds")
def raw_feeds(
    match_id: str | None = None,
    feed_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """Browse persisted original FIBA feed messages, newest first."""
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    query = select(models.RawFeedMessage)
    count_query = select(func.count()).select_from(models.RawFeedMessage)
    if match_id:
        query = query.where(models.RawFeedMessage.match_fiba_id == match_id)
        count_query = count_query.where(models.RawFeedMessage.match_fiba_id == match_id)
    if feed_type:
        query = query.where(models.RawFeedMessage.feed_type == feed_type)
        count_query = count_query.where(models.RawFeedMessage.feed_type == feed_type)
    rows = db.scalars(query.order_by(models.RawFeedMessage.received_at.desc(), models.RawFeedMessage.id.desc()).offset(offset).limit(limit)).all()
    return {
        "total": db.scalar(count_query) or 0,
        "limit": limit,
        "offset": offset,
        "items": [{
            "id": row.id,
            "matchId": row.match_fiba_id,
            "feedType": row.feed_type,
            "receivedAt": row.received_at.isoformat() if row.received_at else None,
            "messageHash": row.message_hash,
            "payload": row.payload,
        } for row in rows],
    }


@app.get("/api/v1/raw-feeds/types")
def raw_feed_types(db: Session = Depends(get_db)):
    rows = db.execute(
        select(models.RawFeedMessage.feed_type, func.count(models.RawFeedMessage.id))
        .group_by(models.RawFeedMessage.feed_type)
        .order_by(models.RawFeedMessage.feed_type.asc())
    ).all()
    return [{"feedType": feed_type, "count": count} for feed_type, count in rows]
