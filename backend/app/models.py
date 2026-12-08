from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base

class Tournament(Base):
    __tablename__ = "tournaments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fiba_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(300))
    abbreviation: Mapped[str | None] = mapped_column(String(120))
    season_year: Mapped[int | None] = mapped_column(Integer)
    gender: Mapped[str | None] = mapped_column(String(40))
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fiba_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(200))
    code: Mapped[str | None] = mapped_column(String(30))
    country_code: Mapped[str | None] = mapped_column(String(10))
    logo_url: Mapped[str | None] = mapped_column(Text)
    raw: Mapped[dict] = mapped_column(JSON, default=dict)

class Player(Base):
    __tablename__ = "players"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fiba_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    first_name: Mapped[str | None] = mapped_column(String(150))
    family_name: Mapped[str | None] = mapped_column(String(150))
    nationality: Mapped[str | None] = mapped_column(String(100))
    dob: Mapped[str | None] = mapped_column(String(30))
    height: Mapped[float | None] = mapped_column(Float)
    raw: Mapped[dict] = mapped_column(JSON, default=dict)

class Match(Base):
    __tablename__ = "matches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fiba_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    tournament_fiba_id: Mapped[str | None] = mapped_column(String(80), index=True)
    match_number: Mapped[str | None] = mapped_column(String(80))
    match_name: Mapped[str | None] = mapped_column(String(100))
    match_time: Mapped[str | None] = mapped_column(String(80))
    match_status: Mapped[str | None] = mapped_column(String(50))
    phase_name: Mapped[str | None] = mapped_column(String(150))
    venue_name: Mapped[str | None] = mapped_column(String(200))
    home_team_fiba_id: Mapped[str | None] = mapped_column(String(80))
    away_team_fiba_id: Mapped[str | None] = mapped_column(String(80))
    home_score: Mapped[int | None] = mapped_column(Integer)
    away_score: Mapped[int | None] = mapped_column(Integer)
    period: Mapped[int | None] = mapped_column(Integer)
    clock: Mapped[str | None] = mapped_column(String(40))
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class MatchRoster(Base):
    __tablename__ = "match_rosters"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_fiba_id: Mapped[str] = mapped_column(String(80), index=True)
    team_fiba_id: Mapped[str] = mapped_column(String(80), index=True)
    player_fiba_id: Mapped[str] = mapped_column(String(80), index=True)
    pno: Mapped[int | None] = mapped_column(Integer)
    shirt_number: Mapped[str | None] = mapped_column(String(20))
    position: Mapped[str | None] = mapped_column(String(20))
    starter: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    captain: Mapped[bool] = mapped_column(Boolean, default=False)
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("match_fiba_id", "team_fiba_id", "player_fiba_id", name="uq_roster_match_team_player"),)

class MatchOfficial(Base):
    __tablename__ = "match_officials"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_fiba_id: Mapped[str] = mapped_column(String(80), index=True)
    role: Mapped[str] = mapped_column(String(80))
    person_fiba_id: Mapped[str | None] = mapped_column(String(80))
    display_name: Mapped[str | None] = mapped_column(String(250))
    nationality: Mapped[str | None] = mapped_column(String(100))
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("match_fiba_id", "role", name="uq_match_official_role"),)

class PlayerMatchStat(Base):
    __tablename__ = "player_match_stats"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_fiba_id: Mapped[str] = mapped_column(String(80), index=True)
    team_fiba_id: Mapped[str] = mapped_column(String(80), index=True)
    player_fiba_id: Mapped[str] = mapped_column(String(80), index=True)
    points: Mapped[int] = mapped_column(Integer, default=0)
    two_made: Mapped[int] = mapped_column(Integer, default=0)
    three_made: Mapped[int] = mapped_column(Integer, default=0)
    ft_made: Mapped[int] = mapped_column(Integer, default=0)
    rebounds: Mapped[int] = mapped_column(Integer, default=0)
    assists: Mapped[int] = mapped_column(Integer, default=0)
    steals: Mapped[int] = mapped_column(Integer, default=0)
    blocks: Mapped[int] = mapped_column(Integer, default=0)
    turnovers: Mapped[int] = mapped_column(Integer, default=0)
    fouls: Mapped[int] = mapped_column(Integer, default=0)
    minutes: Mapped[float] = mapped_column(Float, default=0)
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("match_fiba_id", "team_fiba_id", "player_fiba_id", name="uq_player_stat_match_team_player"),)

class MatchEvent(Base):
    __tablename__ = "match_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_fiba_id: Mapped[str] = mapped_column(String(80), index=True)
    action_number: Mapped[int] = mapped_column(Integer)
    period: Mapped[int | None] = mapped_column(Integer)
    clock: Mapped[str | None] = mapped_column(String(40))
    action_type: Mapped[str | None] = mapped_column(String(100))
    subtype: Mapped[str | None] = mapped_column(String(100))
    side: Mapped[str | None] = mapped_column(String(30))
    score1: Mapped[int | None] = mapped_column(Integer)
    score2: Mapped[int | None] = mapped_column(Integer)
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("match_fiba_id", "action_number", name="uq_match_event_action"),)

class RawFeedMessage(Base):
    __tablename__ = "raw_feed_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    match_fiba_id: Mapped[str | None] = mapped_column(String(80), index=True)
    feed_type: Mapped[str] = mapped_column(String(80), index=True)
    received_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())
    payload: Mapped[dict] = mapped_column(JSON)

class StandingsSnapshot(Base):
    __tablename__ = "standings_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_hash: Mapped[str] = mapped_column(String(64), index=True)
    competitor_fiba_id: Mapped[str | None] = mapped_column(String(80), index=True)
    team_name: Mapped[str | None] = mapped_column(String(200))
    position: Mapped[int | None] = mapped_column(Integer)
    played: Mapped[int | None] = mapped_column(Integer)
    won: Mapped[int | None] = mapped_column(Integer)
    lost: Mapped[int | None] = mapped_column(Integer)
    standing_points: Mapped[float | None] = mapped_column(Float)
    raw: Mapped[dict] = mapped_column(JSON, default=dict)


class LiveFeedSnapshot(Base):
    """Latest complete payload for each live FIBA feed type and match."""
    __tablename__ = "live_feed_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_fiba_id: Mapped[str] = mapped_column(String(80), index=True)
    feed_type: Mapped[str] = mapped_column(String(80), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    received_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("match_fiba_id", "feed_type", name="uq_live_feed_match_type"),)
