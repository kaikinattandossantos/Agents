from __future__ import annotations

from datetime import date, datetime, time

from pydantic import BaseModel


class MatchRead(BaseModel):
    match_id: int
    match_date: date | None = None
    kick_off: time | None = None
    competition_id: int
    season_id: int
    home_team_id: int
    home_team_name: str
    away_team_id: int
    away_team_name: str
    home_score: int | None = None
    away_score: int | None = None
    match_status: str | None = None
    match_status_360: str | None = None
    match_week: int | None = None


class MatchDetailRead(MatchRead):
    competition_stage_id: int | None = None
    last_updated: datetime | None = None
    last_updated_360: datetime | None = None
    stadium_id: int | None = None
    referee_id: int | None = None
    metadata: dict | None = None


class MatchLineupPlayerPositionRead(BaseModel):
    lineup_player_id: int
    sort_order: int | None = None
    position_id: int | None = None
    position_name: str | None = None
    from_time: str | None = None
    to_time: str | None = None
    from_period: int | None = None
    to_period: int | None = None
    start_reason: str | None = None
    end_reason: str | None = None


class MatchLineupPlayerCardRead(BaseModel):
    lineup_player_id: int
    sort_order: int | None = None
    card_time: str | None = None
    card_type: str | None = None
    reason: str | None = None
    period: int | None = None


class MatchLineupPlayerRead(BaseModel):
    lineup_player_id: int
    match_id: int
    team_id: int
    player_id: int
    player_name: str
    player_nickname: str | None = None
    jersey_number: int | None = None
    lineup_order: int | None = None
    country_name: str | None = None
    positions: list[MatchLineupPlayerPositionRead]
    cards: list[MatchLineupPlayerCardRead]


class MatchLineupTeamRead(BaseModel):
    team_id: int
    team_name: str | None = None
    players: list[MatchLineupPlayerRead]
