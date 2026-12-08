import hashlib, json
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import (Tournament, Team, Player, Match, MatchRoster, MatchOfficial,
                     PlayerMatchStat, MatchEvent, RawFeedMessage, StandingsSnapshot, LiveFeedSnapshot)

def _id(value):
    return str(value) if value not in (None, "", 0, "0") else None

def _logo_url(obj):
    logo = (obj or {}).get("logo") or {}
    for size in ("S1", "T1", "M1", "L1"):
        if isinstance(logo.get(size), dict) and logo[size].get("url"):
            return logo[size]["url"]
    return None

def _upsert(db: Session, model, key_fields: dict, values: dict):
    stmt = select(model).filter_by(**key_fields)
    row = db.scalar(stmt)
    if row is None:
        row = model(**key_fields, **values)
        db.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
    db.flush()
    return row

def _team_for_number(db, match_id, team_number):
    # Match roster team mapping is established by the FIBA teams feed.
    mapping = db.execute(select(MatchRoster.team_fiba_id).where(
        MatchRoster.match_fiba_id == match_id,
        MatchRoster.raw["teamNumber"].as_integer() == int(team_number)
    ).limit(1)).scalar_one_or_none()
    return mapping

def _message_match_id(message: dict):
    """Extract a match ID only when the payload explicitly identifies one."""
    direct = _id(message.get("matchId"))
    if direct:
        return direct
    match = message.get("match")
    if isinstance(match, dict):
        direct = _id(match.get("matchId"))
        if direct:
            return direct
    for key in ("context", "currentMatch", "matchInformation"):
        nested = message.get(key)
        if isinstance(nested, dict):
            direct = _message_match_id(nested)
            if direct:
                return direct
    return None


def _normalise_match_status(value):
    status = str(value or "").strip().upper().replace("-", "_").replace(" ", "_")
    if status in {"INPROGRESS", "STARTED", "LIVE"}:
        return "IN_PROGRESS"
    return status or None


def process_message(db: Session, message: dict, context_match_id: str | None):
    feed_type = str(message.get("type", "unknown"))
    # Prefer the ID embedded in the actual feed over possibly stale agent context.
    match_id = _message_match_id(message) or _id(context_match_id)

    # A matchInformation message is authoritative even if the envelope omitted matchId.
    match_info = message.get("match") or {} if feed_type == "matchInformation" else {}
    if feed_type == "matchInformation":
        match_id = _id(match_info.get("matchId")) or match_id

    # Include the resolved match context in deduplication and raw storage.
    digest_source = f"{match_id or 'no-match'}|" + json.dumps(message, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(digest_source.encode()).hexdigest()
    existing = db.scalar(select(RawFeedMessage).where(RawFeedMessage.message_hash == digest))
    if existing:
        return {"duplicate": True, "feedType": feed_type, "matchId": match_id}

    # Create a minimal match as soon as any match-scoped feed identifies it.
    # Later matchInformation/schedule/teams feeds enrich this same unique FIBA ID.
    if match_id and feed_type != "standings":
        initial = {}
        if feed_type == "status":
            initial["match_status"] = _normalise_match_status(message.get("status"))
            initial["clock"] = message.get("clock")
            initial["period"] = (message.get("period") or {}).get("current")
            for score in message.get("scores") or []:
                if score.get("teamNumber") == 1:
                    initial["home_score"] = score.get("score")
                elif score.get("teamNumber") == 2:
                    initial["away_score"] = score.get("score")
            initial["raw"] = {"latestStatus": message}
        _upsert(db, Match, {"fiba_id": match_id}, initial)

    db.add(RawFeedMessage(message_hash=digest, match_fiba_id=match_id, feed_type=feed_type, payload=message))
    db.flush()

    # Keep the latest complete message per feed type for low-latency live outputs.
    if match_id:
        snapshot = db.scalar(select(LiveFeedSnapshot).where(
            LiveFeedSnapshot.match_fiba_id == match_id,
            LiveFeedSnapshot.feed_type == feed_type,
        ))
        if snapshot is None:
            db.add(LiveFeedSnapshot(match_fiba_id=match_id, feed_type=feed_type, payload=message))
        else:
            snapshot.payload = message
        db.flush()

    if feed_type == "matchInformation":
        comp, venue, league, match = (message.get(k) or {} for k in ("competition", "venue", "league", "match"))
        comp_id = _id(comp.get("competitionId"))
        if comp_id:
            _upsert(db, Tournament, {"fiba_id": comp_id}, {
                "name": comp.get("competitionName"), "abbreviation": comp.get("competitionAbbrev"),
                "season_year": comp.get("year"), "gender": comp.get("gender"), "raw": comp})
        fmid = _id(match.get("matchId")) or match_id
        if fmid:
            values = {
                "tournament_fiba_id": comp_id, "match_number": _id(match.get("matchNumber")),
                "match_name": match.get("matchName"), "match_time": match.get("matchTime"),
                "phase_name": match.get("phaseName"), "venue_name": venue.get("venueName"), "raw": message}
            _upsert(db, Match, {"fiba_id": fmid}, {k: v for k, v in values.items() if v is not None})
            match_id = fmid

    elif feed_type == "schedule":
        for item in message.get("matches", []):
            fmid = _id(item.get("matchId"))
            if not fmid:
                continue
            competitors = item.get("competitors") or []
            home = next((c for c in competitors if c.get("isHomeCompetitor") == 1), None)
            away = next((c for c in competitors if c.get("isHomeCompetitor") == 0), None)
            values = {
                "match_number": _id(item.get("matchNumber")), "match_name": item.get("matchName"),
                "match_time": item.get("matchTimeUTC") or item.get("matchTime"),
                "match_status": _normalise_match_status(item.get("matchStatus")),
                "phase_name": item.get("phaseName"),
                "home_team_fiba_id": _id(home.get("teamId")) if home else None,
                "away_team_fiba_id": _id(away.get("teamId")) if away else None,
                "home_score": int(home["scoreString"]) if home and str(home.get("scoreString", "")).isdigit() else None,
                "away_score": int(away["scoreString"]) if away and str(away.get("scoreString", "")).isdigit() else None,
                "raw": item}
            _upsert(db, Match, {"fiba_id": fmid}, {k: v for k, v in values.items() if v is not None})

    elif feed_type == "teams" and match_id:
        for team in message.get("teams", []):
            detail = team.get("detail") or {}
            team_id = _id(detail.get("teamId"))
            if not team_id:
                continue
            _upsert(db, Team, {"fiba_id": team_id}, {
                "name": detail.get("teamName"), "code": detail.get("teamCode"),
                "country_code": detail.get("countryCodeIOC") or detail.get("countryCode"),
                "logo_url": _logo_url(detail), "raw": detail})
            for p in team.get("players", []):
                pid = _id(p.get("personId"))
                if not pid:
                    continue
                _upsert(db, Player, {"fiba_id": pid}, {
                    "first_name": p.get("firstName"), "family_name": p.get("familyName"),
                    "nationality": p.get("nationality"), "dob": p.get("dob"), "height": p.get("height"), "raw": p})
                roster_raw = dict(p)
                roster_raw["teamNumber"] = team.get("teamNumber")
                _upsert(db, MatchRoster, {"match_fiba_id": match_id, "team_fiba_id": team_id, "player_fiba_id": pid}, {
                    "pno": p.get("pno"), "shirt_number": str(p.get("shirtNumber") or ""),
                    "position": p.get("playingPosition"), "starter": bool(p.get("starter")),
                    "active": bool(p.get("active")), "captain": bool(p.get("captain")), "raw": roster_raw})
            match = db.scalar(select(Match).where(Match.fiba_id == match_id))
            if match:
                if int(team.get("teamNumber", 0)) == 1:
                    match.home_team_fiba_id = team_id
                elif int(team.get("teamNumber", 0)) == 2:
                    match.away_team_fiba_id = team_id

    elif feed_type == "officials" and match_id:
        for role, person in message.items():
            if role == "type":
                continue
            people = person if isinstance(person, list) else [person]
            for index, official in enumerate(people):
                if not isinstance(official, dict):
                    continue
                role_key = f"{role}:{index + 1}" if isinstance(person, list) else role
                display = " ".join(x for x in [official.get("firstName"), official.get("familyName")] if x).strip() or None
                _upsert(db, MatchOfficial, {"match_fiba_id": match_id, "role": role_key}, {
                    "person_fiba_id": _id(official.get("personId")), "display_name": display,
                    "nationality": official.get("nationality"), "raw": official})

    elif feed_type == "boxscore" and match_id:
        match = db.scalar(select(Match).where(Match.fiba_id == match_id))
        for team in message.get("teams", []):
            team_number = int(team.get("teamNumber", 0))
            team_id = (match.home_team_fiba_id if team_number == 1 else match.away_team_fiba_id if team_number == 2 else None) if match else None
            if not team_id:
                continue
            roster = db.scalars(select(MatchRoster).where(
                MatchRoster.match_fiba_id == match_id, MatchRoster.team_fiba_id == team_id)).all()
            for stat in ((team.get("total") or {}).get("players") or []):
                roster_row = next((r for r in roster if r.pno == stat.get("pno")), None)
                if not roster_row:
                    continue
                _upsert(db, PlayerMatchStat, {"match_fiba_id": match_id, "team_fiba_id": team_id,
                    "player_fiba_id": roster_row.player_fiba_id}, {
                    "points": int(stat.get("sPoints") or 0), "two_made": int(stat.get("sTwoPointersMade") or 0),
                    "three_made": int(stat.get("sThreePointersMade") or 0), "ft_made": int(stat.get("sFreeThrowsMade") or 0),
                    "rebounds": int(stat.get("sReboundsTotal") or 0), "assists": int(stat.get("sAssists") or 0),
                    "steals": int(stat.get("sSteals") or 0), "blocks": int(stat.get("sBlocks") or 0),
                    "turnovers": int(stat.get("sTurnovers") or 0), "fouls": int(stat.get("sFoulsPersonal") or 0),
                    "minutes": float(stat.get("sMinutes") or 0), "raw": stat})
            if match and team.get("total", {}).get("team"):
                totals = team["total"]["team"]
                if team_number == 1:
                    match.home_score = int(totals.get("sPoints") or 0)
                elif team_number == 2:
                    match.away_score = int(totals.get("sPoints") or 0)

    elif feed_type == "playbyplay" and match_id:
        for action in message.get("actions", []):
            number = action.get("actionNumber")
            if number is None:
                continue
            _upsert(db, MatchEvent, {"match_fiba_id": match_id, "action_number": int(number)}, {
                "period": action.get("period"), "clock": action.get("clock"),
                "action_type": action.get("actionType"), "subtype": action.get("subType"),
                "side": action.get("side"), "score1": action.get("score1"), "score2": action.get("score2"), "raw": action})

    elif feed_type == "status" and match_id:
        match = db.scalar(select(Match).where(Match.fiba_id == match_id))
        if match:
            period = message.get("period") or {}
            match.period = period.get("current")
            match.clock = message.get("clock")
            status = _normalise_match_status(message.get("status"))
            if status:
                match.match_status = status
            for score in message.get("scores") or []:
                team_num = score.get("teamNumber")
                if team_num == 1:
                    match.home_score = score.get("score")
                elif team_num == 2:
                    match.away_score = score.get("score")
            match.raw = {**(match.raw or {}), "latestStatus": message}

    elif feed_type == "standings":
        for row in message.get("standings", []):
            db.add(StandingsSnapshot(message_hash=digest, competitor_fiba_id=_id(row.get("competitorId")),
                team_name=row.get("teamName") or None, position=row.get("position"), played=row.get("played"),
                won=row.get("won"), lost=row.get("lost"), standing_points=row.get("standingPoints"), raw=row))

    return {"duplicate": False, "feedType": feed_type, "matchId": match_id, "messageHash": digest}
