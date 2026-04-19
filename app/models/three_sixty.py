from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ThreeSixtyFrame(Base):
    __tablename__ = "three_sixty_frames"

    event_uuid: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("events.id"), primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.match_id"), nullable=False, index=True)
    visible_area: Mapped[list[float] | None] = mapped_column(JSONB)


class ThreeSixtyFramePlayer(Base):
    __tablename__ = "three_sixty_frame_players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_uuid: Mapped[str] = mapped_column(ForeignKey("three_sixty_frames.event_uuid"), nullable=False, index=True)
    sort_order: Mapped[int | None] = mapped_column(Integer)
    player_id: Mapped[int | None] = mapped_column(ForeignKey("players.player_id"), index=True)
    position_id: Mapped[int | None] = mapped_column(ForeignKey("positions.position_id"), index=True)
    teammate: Mapped[bool | None] = mapped_column(Boolean)
    actor: Mapped[bool | None] = mapped_column(Boolean)
    keeper: Mapped[bool | None] = mapped_column(Boolean)
    location_x: Mapped[float | None] = mapped_column(Numeric(8, 3))
    location_y: Mapped[float | None] = mapped_column(Numeric(8, 3))
    extra_data: Mapped[dict | None] = mapped_column(JSONB)
