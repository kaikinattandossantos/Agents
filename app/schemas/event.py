from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel


class EventRead(BaseModel):
    event_id: str
    match_id: int
    index: int | None = None
    period: int | None = None
    timestamp: str | None = None
    minute: int | None = None
    second: int | None = None
    possession: int | None = None
    possession_team_id: int | None = None
    play_pattern_id: int | None = None
    play_pattern_name: str | None = None
    team_id: int | None = None
    team_name: str | None = None
    player_id: int | None = None
    player_name: str | None = None
    position_id: int | None = None
    position_name: str | None = None
    type_id: int | None = None
    type_name: str | None = None
    location_x: Decimal | None = None
    location_y: Decimal | None = None
    location_z: Decimal | None = None
    duration: Decimal | None = None
    under_pressure: bool | None = None
    off_camera: bool | None = None
    out: bool | None = None
    counterpress: bool | None = None
    event_data: dict | None = None
