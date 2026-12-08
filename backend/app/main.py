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
