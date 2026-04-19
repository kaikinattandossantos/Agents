from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class CompetitionSeasonRead(BaseModel):
    competition_id: int
    competition_name: str
    country_name: str | None = None
    competition_gender: str | None = None
    competition_international: bool | None = None
    competition_youth: bool | None = None
    season_id: int
    season_name: str
    match_updated: datetime | None = None
    match_updated_360: datetime | None = None
    match_available: datetime | None = None
    match_available_360: datetime | None = None


class PlayerRead(BaseModel):
    player_id: int
    player_name: str
    player_nickname: str | None = None
    country_id: int | None = None
    country_name: str | None = None


class TeamRead(BaseModel):
    team_id: int
    team_name: str
    team_gender: str | None = None
    team_group: str | None = None
    country_id: int | None = None
    country_name: str | None = None
