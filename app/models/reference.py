from __future__ import annotations

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Country(Base):
    __tablename__ = "countries"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)


class Competition(Base):
    __tablename__ = "competitions"

    id: Mapped[int] = mapped_column("competition_id", Integer, primary_key=True)
    competition_name: Mapped[str] = mapped_column(String(255), nullable=False)
    country_name: Mapped[str | None] = mapped_column(String(255))
    competition_gender: Mapped[str | None] = mapped_column(String(32))
    competition_international: Mapped[bool | None] = mapped_column(Boolean)
    competition_youth: Mapped[bool | None] = mapped_column(Boolean)

    seasons: Mapped[list["CompetitionSeason"]] = relationship(back_populates="competition")


class Season(Base):
    __tablename__ = "seasons"

    id: Mapped[int] = mapped_column("season_id", Integer, primary_key=True)
    season_name: Mapped[str] = mapped_column(String(255), nullable=False)

    competitions: Mapped[list["CompetitionSeason"]] = relationship(back_populates="season")


class CompetitionSeason(Base):
    __tablename__ = "competitions_seasons"
    __table_args__ = (
        UniqueConstraint("competition_id", "season_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.competition_id"), nullable=False)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.season_id"), nullable=False)
    match_updated: Mapped[DateTime | None] = mapped_column(DateTime(timezone=False))
    match_updated_360: Mapped[DateTime | None] = mapped_column(DateTime(timezone=False))
    match_available: Mapped[DateTime | None] = mapped_column(DateTime(timezone=False))
    match_available_360: Mapped[DateTime | None] = mapped_column(DateTime(timezone=False))

    competition: Mapped[Competition] = relationship(back_populates="seasons")
    season: Mapped[Season] = relationship(back_populates="competitions")


class CompetitionStage(Base):
    __tablename__ = "competition_stages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column("team_id", Integer, primary_key=True)
    team_name: Mapped[str] = mapped_column(String(255), nullable=False)
    team_gender: Mapped[str | None] = mapped_column(String(32))
    team_group: Mapped[str | None] = mapped_column(String(255))
    country_id: Mapped[int | None] = mapped_column(ForeignKey("countries.id"))

    country: Mapped[Country | None] = relationship()


class Player(Base):
    __tablename__ = "players"

    id: Mapped[int] = mapped_column("player_id", Integer, primary_key=True)
    player_name: Mapped[str] = mapped_column(String(255), nullable=False)
    player_nickname: Mapped[str | None] = mapped_column(String(255))
    country_id: Mapped[int | None] = mapped_column(ForeignKey("countries.id"))

    country: Mapped[Country | None] = relationship()


class Manager(Base):
    __tablename__ = "managers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    manager_name: Mapped[str] = mapped_column(String(255), nullable=False)
    manager_nickname: Mapped[str | None] = mapped_column(String(255))
    date_of_birth: Mapped[Date | None] = mapped_column(Date)
    country_id: Mapped[int | None] = mapped_column(ForeignKey("countries.id"))

    country: Mapped[Country | None] = relationship()


class Stadium(Base):
    __tablename__ = "stadiums"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    stadium_name: Mapped[str] = mapped_column(String(255), nullable=False)
    country_id: Mapped[int | None] = mapped_column(ForeignKey("countries.id"))

    country: Mapped[Country | None] = relationship()


class Referee(Base):
    __tablename__ = "referees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    referee_name: Mapped[str] = mapped_column(String(255), nullable=False)
    country_id: Mapped[int | None] = mapped_column(ForeignKey("countries.id"))

    country: Mapped[Country | None] = relationship()


class Position(Base):
    __tablename__ = "positions"

    id: Mapped[int] = mapped_column("position_id", Integer, primary_key=True)
    position_name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)


class EventType(Base):
    __tablename__ = "event_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)


class PlayPattern(Base):
    __tablename__ = "play_patterns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
