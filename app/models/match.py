from __future__ import annotations

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, Time, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column("match_id", Integer, primary_key=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.competition_id"), nullable=False, index=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.season_id"), nullable=False, index=True)
    competition_stage_id: Mapped[int | None] = mapped_column(ForeignKey("competition_stages.id"), index=True)
    match_date: Mapped[Date | None] = mapped_column(Date, index=True)
    kick_off: Mapped[Time | None] = mapped_column(Time(timezone=False))
    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"), nullable=False, index=True)
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"), nullable=False, index=True)
    home_score: Mapped[int | None] = mapped_column(Integer)
    away_score: Mapped[int | None] = mapped_column(Integer)
    match_status: Mapped[str | None] = mapped_column(String(64))
    match_status_360: Mapped[str | None] = mapped_column(String(64))
    last_updated: Mapped[DateTime | None] = mapped_column(DateTime(timezone=False))
    last_updated_360: Mapped[DateTime | None] = mapped_column(DateTime(timezone=False))
    match_week: Mapped[int | None] = mapped_column(Integer)
    stadium_id: Mapped[int | None] = mapped_column(ForeignKey("stadiums.id"), index=True)
    referee_id: Mapped[int | None] = mapped_column(ForeignKey("referees.id"), index=True)
    metadata_json: Mapped[dict | None] = mapped_column("metadata", JSONB)


class MatchManager(Base):
    __tablename__ = "match_managers"
    __table_args__ = (
        UniqueConstraint("match_id", "team_id", "manager_id", "manager_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.match_id"), nullable=False, index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"), nullable=False, index=True)
    manager_id: Mapped[int] = mapped_column(ForeignKey("managers.id"), nullable=False, index=True)
    manager_role: Mapped[str] = mapped_column(String(32), nullable=False)
    sort_order: Mapped[int | None] = mapped_column(Integer)


class MatchLineup(Base):
    __tablename__ = "match_lineups"
    __table_args__ = (
        UniqueConstraint("match_id", "team_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.match_id"), nullable=False, index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"), nullable=False, index=True)


class MatchLineupPlayer(Base):
    __tablename__ = "match_lineup_players"
    __table_args__ = (
        UniqueConstraint("match_id", "team_id", "player_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.match_id"), nullable=False, index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.team_id"), nullable=False, index=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.player_id"), nullable=False, index=True)
    country_id: Mapped[int | None] = mapped_column(ForeignKey("countries.id"))
    jersey_number: Mapped[int | None] = mapped_column(Integer)
    player_nickname: Mapped[str | None] = mapped_column(String(255))
    lineup_order: Mapped[int | None] = mapped_column(Integer)


class MatchLineupPlayerPosition(Base):
    __tablename__ = "match_lineup_player_positions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lineup_player_id: Mapped[int] = mapped_column(ForeignKey("match_lineup_players.id"), nullable=False, index=True)
    position_id: Mapped[int | None] = mapped_column(ForeignKey("positions.position_id"), index=True)
    sort_order: Mapped[int | None] = mapped_column(Integer)
    from_time: Mapped[str | None] = mapped_column(String(16))
    to_time: Mapped[str | None] = mapped_column(String(16))
    from_period: Mapped[int | None] = mapped_column(Integer)
    to_period: Mapped[int | None] = mapped_column(Integer)
    start_reason: Mapped[str | None] = mapped_column(String(128))
    end_reason: Mapped[str | None] = mapped_column(String(128))


class MatchLineupPlayerCard(Base):
    __tablename__ = "match_lineup_player_cards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lineup_player_id: Mapped[int] = mapped_column(ForeignKey("match_lineup_players.id"), nullable=False, index=True)
    sort_order: Mapped[int | None] = mapped_column(Integer)
    card_time: Mapped[str | None] = mapped_column(String(16))
    card_type: Mapped[str | None] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(String(255))
    period: Mapped[int | None] = mapped_column(Integer)
