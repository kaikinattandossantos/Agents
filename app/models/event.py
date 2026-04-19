from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Event(Base):
    __tablename__ = "events"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.match_id"), nullable=False, index=True)
    index: Mapped[int | None] = mapped_column(Integer, index=True)
    period: Mapped[int | None] = mapped_column(Integer, index=True)
    timestamp: Mapped[str | None] = mapped_column(String(16))
    minute: Mapped[int | None] = mapped_column(Integer, index=True)
    second: Mapped[int | None] = mapped_column(Integer)
    possession: Mapped[int | None] = mapped_column(Integer, index=True)
    possession_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.team_id"), index=True)
    play_pattern_id: Mapped[int | None] = mapped_column(ForeignKey("play_patterns.id"), index=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.team_id"), index=True)
    player_id: Mapped[int | None] = mapped_column(ForeignKey("players.player_id"), index=True)
    position_id: Mapped[int | None] = mapped_column(ForeignKey("positions.position_id"), index=True)
    type_id: Mapped[int | None] = mapped_column(ForeignKey("event_types.id"), index=True)
    location_x: Mapped[float | None] = mapped_column(Numeric(8, 3))
    location_y: Mapped[float | None] = mapped_column(Numeric(8, 3))
    location_z: Mapped[float | None] = mapped_column(Numeric(8, 3))
    duration: Mapped[float | None] = mapped_column(Numeric(10, 4))
    under_pressure: Mapped[bool | None] = mapped_column(Boolean)
    off_camera: Mapped[bool | None] = mapped_column(Boolean)
    out: Mapped[bool | None] = mapped_column(Boolean)
    counterpress: Mapped[bool | None] = mapped_column(Boolean)
    event_data: Mapped[dict | None] = mapped_column(JSONB)


class EventRelatedEvent(Base):
    __tablename__ = "event_related_events"
    __table_args__ = (
        UniqueConstraint("event_id", "related_event_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), nullable=False, index=True)
    related_event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), nullable=False, index=True)


class EventFreezeFrame(Base):
    __tablename__ = "event_freeze_frames"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), nullable=False, index=True)
    sort_order: Mapped[int | None] = mapped_column(Integer)
    player_id: Mapped[int | None] = mapped_column(ForeignKey("players.player_id"), index=True)
    position_id: Mapped[int | None] = mapped_column(ForeignKey("positions.position_id"), index=True)
    teammate: Mapped[bool | None] = mapped_column(Boolean)
    actor: Mapped[bool | None] = mapped_column(Boolean)
    keeper: Mapped[bool | None] = mapped_column(Boolean)
    location_x: Mapped[float | None] = mapped_column(Numeric(8, 3))
    location_y: Mapped[float | None] = mapped_column(Numeric(8, 3))
    extra_data: Mapped[dict | None] = mapped_column(JSONB)
