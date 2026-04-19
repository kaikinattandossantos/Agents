from __future__ import annotations

import logging
import time as time_module
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models import (
    Base,
    Competition,
    CompetitionSeason,
    CompetitionStage,
    Country,
    Event,
    EventFreezeFrame,
    EventRelatedEvent,
    EventType,
    Manager,
    Match,
    MatchLineup,
    MatchLineupPlayer,
    MatchLineupPlayerCard,
    MatchLineupPlayerPosition,
    MatchManager,
    PlayPattern,
    Player,
    Position,
    Referee,
    Season,
    Stadium,
    Team,
    ThreeSixtyFrame,
    ThreeSixtyFramePlayer,
)
from app.services.dataset import DatasetLayout, discover_dataset_layout, load_json

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ImportOptions:
    search_root: Path
    dataset_root: Path | None = None
    strict: bool = False
    commit_each_file: bool = True
    upsert_batch_size: int = 500
    shard_index: int = 0
    shard_count: int = 1
    max_retries: int = 3


@dataclass(slots=True)
class ImportStats:
    competitions: int = 0
    matches: int = 0
    lineup_files: int = 0
    events_files: int = 0
    three_sixty_files: int = 0
    errors: list[str] = field(default_factory=list)


def init_db(session: Session) -> None:
    Base.metadata.create_all(bind=session.get_bind())


class StatsBombImporter:
    def __init__(self, session: Session, options: ImportOptions) -> None:
        self.session = session
        self.options = options
        self.layout = discover_dataset_layout(options.search_root, options.dataset_root)
        self.stats = ImportStats()
        self._dimension_cache: dict[str, set[int]] = {
            "countries": set(),
            "teams": set(),
            "players": set(),
            "managers": set(),
            "positions": set(),
            "event_types": set(),
            "play_patterns": set(),
            "competition_stages": set(),
            "stadiums": set(),
            "referees": set(),
            "competitions": set(),
            "seasons": set(),
        }
        self._prime_dimension_cache()

    def import_all(self) -> ImportStats:
        logger.info("Detected dataset layout: %s", self.layout.summary())
        self.import_competitions()
        self.import_matches()
        self.import_lineups()
        self.import_events()
        self.import_three_sixty()
        return self.stats

    def import_competitions(self) -> None:
        payload = load_json(self.layout.competitions_file)
        competition_rows: dict[int, dict[str, Any]] = {}
        season_rows: dict[int, dict[str, Any]] = {}
        competition_season_rows: list[dict[str, Any]] = []

        for item in payload:
            competition_id = item["competition_id"]
            season_id = item["season_id"]
            competition_rows[competition_id] = {
                "competition_id": competition_id,
                "competition_name": item.get("competition_name"),
                "country_name": item.get("country_name"),
                "competition_gender": item.get("competition_gender"),
                "competition_international": item.get("competition_international"),
                "competition_youth": item.get("competition_youth"),
            }
            season_rows[season_id] = {
                "season_id": season_id,
                "season_name": item.get("season_name"),
            }
            competition_season_rows.append(
                {
                    "competition_id": competition_id,
                    "season_id": season_id,
                    "match_updated": parse_datetime(item.get("match_updated")),
                    "match_updated_360": parse_datetime(item.get("match_updated_360")),
                    "match_available": parse_datetime(item.get("match_available")),
                    "match_available_360": parse_datetime(item.get("match_available_360")),
                }
            )

        upsert_rows(
            self.session,
            Competition.__table__,
            list(competition_rows.values()),
            ["competition_id"],
        )
        upsert_rows(self.session, Season.__table__, list(season_rows.values()), ["season_id"])
        upsert_rows(
            self.session,
            CompetitionSeason.__table__,
            competition_season_rows,
            ["competition_id", "season_id"],
        )
        self._dimension_cache["competitions"].update(competition_rows)
        self._dimension_cache["seasons"].update(season_rows)
        self.stats.competitions = len(competition_season_rows)
        self._commit_if_needed()
        logger.info("Imported %s competition-season pairs", len(competition_season_rows))

    def import_matches(self) -> None:
        for matches_file in self._sharded_paths(sorted(self.layout.matches_dir.glob("*/*.json"))):
            self._run_with_retries(matches_file, self._import_matches_file)

    def _import_matches_file(self, matches_file: Path) -> None:
        payload = load_json(matches_file)
        for item in payload:
            competition = item.get("competition", {})
            season = item.get("season", {})
            self._upsert_competition_record(competition, item)
            self._upsert_season_record(season)
            stage = item.get("competition_stage")
            if stage:
                self._upsert_competition_stage(stage)

            home_team = item.get("home_team", {})
            away_team = item.get("away_team", {})
            self._upsert_team(home_team, "home_team")
            self._upsert_team(away_team, "away_team")

            stadium = item.get("stadium")
            if stadium:
                self._upsert_stadium(stadium)

            referee = item.get("referee")
            if referee:
                self._upsert_referee(referee)

            match_row = {
                "match_id": item["match_id"],
                "competition_id": competition.get("competition_id"),
                "season_id": season.get("season_id"),
                "competition_stage_id": stage.get("id") if stage else None,
                "match_date": parse_date(item.get("match_date")),
                "kick_off": parse_time(item.get("kick_off")),
                "home_team_id": home_team.get("home_team_id"),
                "away_team_id": away_team.get("away_team_id"),
                "home_score": item.get("home_score"),
                "away_score": item.get("away_score"),
                "match_status": item.get("match_status"),
                "match_status_360": item.get("match_status_360"),
                "last_updated": parse_datetime(item.get("last_updated")),
                "last_updated_360": parse_datetime(item.get("last_updated_360")),
                "match_week": item.get("match_week"),
                "stadium_id": stadium.get("id") if stadium else None,
                "referee_id": referee.get("id") if referee else None,
                "metadata": item.get("metadata"),
            }
            upsert_rows(self.session, Match.__table__, [match_row], ["match_id"])

            self._replace_match_managers(
                item["match_id"],
                home_team.get("home_team_id"),
                home_team.get("managers", []),
                "home",
            )
            self._replace_match_managers(
                item["match_id"],
                away_team.get("away_team_id"),
                away_team.get("managers", []),
                "away",
            )
            self.stats.matches += 1

        self._commit_if_needed()
        logger.info("Imported matches from %s", matches_file)

    def import_lineups(self) -> None:
        pending_lineup_files = self._filter_unimported_match_files(
            sorted(self.layout.lineups_dir.glob("*.json")),
            MatchLineup.match_id,
        )
        for lineups_file in self._sharded_paths(pending_lineup_files):
            self._run_with_retries(lineups_file, self._import_lineups_file)

    def _import_lineups_file(self, lineups_file: Path) -> None:
        payload = load_json(lineups_file)
        match_id = int(lineups_file.stem)

        lineup_player_subquery = (
            select(MatchLineupPlayer.id).where(MatchLineupPlayer.match_id == match_id).scalar_subquery()
        )
        self.session.execute(
            delete(MatchLineupPlayerPosition).where(
                MatchLineupPlayerPosition.lineup_player_id.in_(lineup_player_subquery)
            )
        )
        self.session.execute(
            delete(MatchLineupPlayerCard).where(
                MatchLineupPlayerCard.lineup_player_id.in_(lineup_player_subquery)
            )
        )
        self.session.execute(delete(MatchLineupPlayer).where(MatchLineupPlayer.match_id == match_id))
        self.session.execute(delete(MatchLineup).where(MatchLineup.match_id == match_id))

        lineup_rows: list[dict[str, Any]] = []
        lineup_player_rows: list[dict[str, Any]] = []
        pending_positions: list[tuple[int, int, list[dict[str, Any]]]] = []
        pending_cards: list[tuple[int, int, list[dict[str, Any]]]] = []

        for team_payload in payload:
            self._upsert_team(team_payload)
            lineup_rows.append({"match_id": match_id, "team_id": team_payload["team_id"]})

            for lineup_order, player_payload in enumerate(team_payload.get("lineup", []), start=1):
                player_country = player_payload.get("country")
                self._upsert_country(player_country)
                self._upsert_player(player_payload)

                lineup_player_rows.append(
                    {
                        "match_id": match_id,
                        "team_id": team_payload["team_id"],
                        "player_id": player_payload["player_id"],
                        "country_id": player_country.get("id") if player_country else None,
                        "jersey_number": player_payload.get("jersey_number"),
                        "player_nickname": player_payload.get("player_nickname"),
                        "lineup_order": lineup_order,
                    }
                )
                pending_positions.append(
                    (
                        team_payload["team_id"],
                        player_payload["player_id"],
                        player_payload.get("positions", []),
                    )
                )
                pending_cards.append(
                    (
                        team_payload["team_id"],
                        player_payload["player_id"],
                        player_payload.get("cards", []),
                    )
                )

        upsert_rows(self.session, MatchLineup.__table__, lineup_rows, ["match_id", "team_id"])
        upsert_rows(
            self.session,
            MatchLineupPlayer.__table__,
            lineup_player_rows,
            ["match_id", "team_id", "player_id"],
        )

        lineup_player_id_map = {
            (row.team_id, row.player_id): row.id
            for row in self.session.execute(
                select(
                    MatchLineupPlayer.id,
                    MatchLineupPlayer.team_id,
                    MatchLineupPlayer.player_id,
                ).where(MatchLineupPlayer.match_id == match_id)
            )
        }

        position_rows: list[dict[str, Any]] = []
        for team_id, player_id, positions in pending_positions:
            lineup_player_id = lineup_player_id_map[(team_id, player_id)]
            for sort_order, position_payload in enumerate(positions, start=1):
                self._upsert_position(position_payload)
                position_rows.append(
                    {
                        "lineup_player_id": lineup_player_id,
                        "position_id": position_payload.get("position_id"),
                        "sort_order": sort_order,
                        "from_time": position_payload.get("from"),
                        "to_time": position_payload.get("to"),
                        "from_period": position_payload.get("from_period"),
                        "to_period": position_payload.get("to_period"),
                        "start_reason": position_payload.get("start_reason"),
                        "end_reason": position_payload.get("end_reason"),
                    }
                )

        card_rows: list[dict[str, Any]] = []
        for team_id, player_id, cards in pending_cards:
            lineup_player_id = lineup_player_id_map[(team_id, player_id)]
            for sort_order, card_payload in enumerate(cards, start=1):
                card_rows.append(
                    {
                        "lineup_player_id": lineup_player_id,
                        "sort_order": sort_order,
                        "card_time": card_payload.get("time"),
                        "card_type": card_payload.get("card_type"),
                        "reason": card_payload.get("reason"),
                        "period": card_payload.get("period"),
                    }
                )

        insert_ignore_rows(self.session, MatchLineupPlayerPosition.__table__, position_rows, [])
        insert_ignore_rows(self.session, MatchLineupPlayerCard.__table__, card_rows, [])

        self.stats.lineup_files += 1
        self._commit_if_needed()
        logger.info("Imported lineup file %s", lineups_file.name)

    def import_events(self) -> None:
        pending_event_files = self._filter_unimported_match_files(
            sorted(self.layout.events_dir.glob("*.json")),
            Event.match_id,
        )
        for events_file in self._sharded_paths(pending_event_files):
            self._run_with_retries(events_file, self._import_events_file)

    def _import_events_file(self, events_file: Path) -> None:
        payload = load_json(events_file)
        match_id = int(events_file.stem)
        match_has_existing_events = (
            self.session.execute(select(Event.id).where(Event.match_id == match_id).limit(1)).scalar_one_or_none()
            is not None
        )

        event_rows: list[dict[str, Any]] = []
        related_rows: list[dict[str, Any]] = []
        freeze_rows: list[dict[str, Any]] = []
        event_ids: list[str] = []

        for item in payload:
            event_id = item["id"]
            event_ids.append(event_id)
            self._upsert_event_dimensions(item)
            event_rows.append(self._build_event_row(match_id, item))
            related_rows.extend(self._build_related_event_rows(event_id, item.get("related_events", [])))
            freeze_rows.extend(self._build_event_freeze_frame_rows(event_id, item))

        if event_ids and match_has_existing_events:
            self.session.execute(
                delete(EventRelatedEvent).where(
                    EventRelatedEvent.event_id.in_(event_ids) | EventRelatedEvent.related_event_id.in_(event_ids)
                )
            )
            self.session.execute(delete(EventFreezeFrame).where(EventFreezeFrame.event_id.in_(event_ids)))

        if match_has_existing_events:
            upsert_rows(self.session, Event.__table__, event_rows, ["id"])
        else:
            insert_ignore_rows(self.session, Event.__table__, event_rows, ["id"])
        insert_ignore_rows(self.session, EventRelatedEvent.__table__, related_rows, ["event_id", "related_event_id"])
        insert_ignore_rows(self.session, EventFreezeFrame.__table__, freeze_rows, [])

        self.stats.events_files += 1
        self._commit_if_needed()
        logger.info("Imported event file %s", events_file.name)

    def import_three_sixty(self) -> None:
        if not self.layout.three_sixty_dir:
            logger.info("No three-sixty directory detected, skipping 360 import.")
            return

        for three_file in self._sharded_paths(sorted(self.layout.three_sixty_dir.glob("*.json"))):
            self._run_with_retries(three_file, self._import_three_sixty_file)

    def _import_three_sixty_file(self, three_file: Path) -> None:
        payload = load_json(three_file)
        match_id = int(three_file.stem)
        event_ids = [item["event_uuid"] for item in payload]

        existing_event_ids = set(
            self.session.scalars(select(Event.id).where(Event.id.in_(event_ids)))
        )
        if len(existing_event_ids) != len(event_ids):
            missing_count = len(event_ids) - len(existing_event_ids)
            logger.warning(
                "Skipping %s three-sixty frames for %s because the related events are not in the database yet.",
                missing_count,
                three_file.name,
            )
        payload = [item for item in payload if item["event_uuid"] in existing_event_ids]
        event_ids = [item["event_uuid"] for item in payload]

        if event_ids:
            self.session.execute(
                delete(ThreeSixtyFramePlayer).where(ThreeSixtyFramePlayer.event_uuid.in_(event_ids))
            )
            self.session.execute(delete(ThreeSixtyFrame).where(ThreeSixtyFrame.event_uuid.in_(event_ids)))

        frame_rows: list[dict[str, Any]] = []
        player_rows: list[dict[str, Any]] = []
        for item in payload:
            event_uuid = item["event_uuid"]
            frame_rows.append(
                {
                    "event_uuid": event_uuid,
                    "match_id": match_id,
                    "visible_area": item.get("visible_area"),
                }
            )
            for sort_order, frame_player in enumerate(item.get("freeze_frame", []), start=1):
                player_obj = frame_player.get("player")
                position_obj = frame_player.get("position")
                self._upsert_player(player_obj)
                self._upsert_position(position_obj)
                x, y, _ = unpack_location(frame_player.get("location"))
                player_rows.append(
                    {
                        "event_uuid": event_uuid,
                        "sort_order": sort_order,
                        "player_id": player_obj.get("id") if player_obj else None,
                        "position_id": position_obj.get("id") if position_obj else None,
                        "teammate": frame_player.get("teammate"),
                        "actor": frame_player.get("actor"),
                        "keeper": frame_player.get("keeper"),
                        "location_x": x,
                        "location_y": y,
                        "extra_data": keep_remaining(
                            frame_player,
                            {"player", "position", "teammate", "actor", "keeper", "location"},
                        ),
                    }
                )

        upsert_rows(self.session, ThreeSixtyFrame.__table__, frame_rows, ["event_uuid"])
        insert_ignore_rows(self.session, ThreeSixtyFramePlayer.__table__, player_rows, [])

        self.stats.three_sixty_files += 1
        self._commit_if_needed()
        logger.info("Imported three-sixty file %s", three_file.name)

    def _upsert_competition_record(self, competition: dict[str, Any], item: dict[str, Any]) -> None:
        if not competition:
            return
        competition_id = competition.get("competition_id")
        season = item.get("season", {})
        if competition_id and competition_id not in self._dimension_cache["competitions"]:
            upsert_rows(
                self.session,
                Competition.__table__,
                [
                    {
                        "competition_id": competition_id,
                        "competition_name": competition.get("competition_name"),
                        "country_name": competition.get("country_name"),
                    }
                ],
                ["competition_id"],
            )
            self._dimension_cache["competitions"].add(competition_id)
        if season.get("season_id"):
            upsert_rows(
                self.session,
                CompetitionSeason.__table__,
                [
                    {
                        "competition_id": competition_id,
                        "season_id": season.get("season_id"),
                        "match_updated": parse_datetime(item.get("last_updated")),
                        "match_updated_360": parse_datetime(item.get("last_updated_360")),
                    }
                ],
                ["competition_id", "season_id"],
            )

    def _upsert_season_record(self, season: dict[str, Any]) -> None:
        season_id = season.get("season_id")
        if not season_id or season_id in self._dimension_cache["seasons"]:
            return
        insert_ignore_rows(
            self.session,
            Season.__table__,
            [{"season_id": season_id, "season_name": season.get("season_name")}],
            ["season_id"],
        )
        self._dimension_cache["seasons"].add(season_id)

    def _upsert_country(self, country: dict[str, Any] | None) -> None:
        if not country or not country.get("id"):
            return
        country_id = country["id"]
        if country_id in self._dimension_cache["countries"]:
            return
        insert_ignore_rows(
            self.session,
            Country.__table__,
            [{"id": country_id, "name": country.get("name")}],
            ["id"],
        )
        self._dimension_cache["countries"].add(country_id)

    def _upsert_competition_stage(self, stage: dict[str, Any] | None) -> None:
        if not stage or not stage.get("id"):
            return
        stage_id = stage["id"]
        if stage_id in self._dimension_cache["competition_stages"]:
            return
        insert_ignore_rows(
            self.session,
            CompetitionStage.__table__,
            [{"id": stage_id, "name": stage.get("name")}],
            ["id"],
        )
        self._dimension_cache["competition_stages"].add(stage_id)

    def _upsert_team(self, payload: dict[str, Any] | None, prefix: str | None = None) -> None:
        if not payload:
            return
        if prefix:
            team_id = payload.get("team_id") or payload.get(f"{prefix}_id")
            team_name = payload.get("team_name") or payload.get(f"{prefix}_name")
            team_gender = payload.get("team_gender") or payload.get(f"{prefix}_gender")
            team_group = payload.get("team_group") or payload.get(f"{prefix}_group")
        else:
            team_id = payload.get("team_id")
            team_name = payload.get("team_name")
            team_gender = payload.get("team_gender")
            team_group = payload.get("team_group")
        if not team_id:
            return
        country = payload.get("country")
        self._upsert_country(country)
        if team_id in self._dimension_cache["teams"]:
            return
        insert_ignore_rows(
            self.session,
            Team.__table__,
            [
                {
                    "team_id": team_id,
                    "team_name": team_name,
                    "team_gender": team_gender,
                    "team_group": team_group,
                    "country_id": country.get("id") if country else None,
                }
            ],
            ["team_id"],
        )
        self._dimension_cache["teams"].add(team_id)

    def _upsert_player(self, payload: dict[str, Any] | None) -> None:
        if not payload:
            return
        player_id = payload.get("player_id") or payload.get("id")
        player_name = payload.get("player_name") or payload.get("name")
        if not player_id or not player_name:
            return
        if player_id in self._dimension_cache["players"]:
            return
        country = payload.get("country")
        self._upsert_country(country)
        insert_ignore_rows(
            self.session,
            Player.__table__,
            [
                {
                    "player_id": player_id,
                    "player_name": player_name,
                    "player_nickname": payload.get("player_nickname") or payload.get("nickname"),
                    "country_id": country.get("id") if country else None,
                }
            ],
            ["player_id"],
        )
        self._dimension_cache["players"].add(player_id)

    def _upsert_manager(self, payload: dict[str, Any] | None) -> None:
        if not payload or not payload.get("id"):
            return
        manager_id = payload["id"]
        if manager_id in self._dimension_cache["managers"]:
            return
        country = payload.get("country")
        self._upsert_country(country)
        insert_ignore_rows(
            self.session,
            Manager.__table__,
            [
                {
                    "id": manager_id,
                    "manager_name": payload.get("name"),
                    "manager_nickname": payload.get("nickname"),
                    "date_of_birth": parse_date(payload.get("dob")),
                    "country_id": country.get("id") if country else None,
                }
            ],
            ["id"],
        )
        self._dimension_cache["managers"].add(manager_id)

    def _upsert_stadium(self, payload: dict[str, Any]) -> None:
        stadium_id = payload.get("id")
        if not stadium_id or stadium_id in self._dimension_cache["stadiums"]:
            return
        country = payload.get("country")
        self._upsert_country(country)
        insert_ignore_rows(
            self.session,
            Stadium.__table__,
            [
                {
                    "id": stadium_id,
                    "stadium_name": payload.get("name"),
                    "country_id": country.get("id") if country else None,
                }
            ],
            ["id"],
        )
        self._dimension_cache["stadiums"].add(stadium_id)

    def _upsert_referee(self, payload: dict[str, Any]) -> None:
        referee_id = payload.get("id")
        if not referee_id or referee_id in self._dimension_cache["referees"]:
            return
        country = payload.get("country")
        self._upsert_country(country)
        insert_ignore_rows(
            self.session,
            Referee.__table__,
            [
                {
                    "id": referee_id,
                    "referee_name": payload.get("name"),
                    "country_id": country.get("id") if country else None,
                }
            ],
            ["id"],
        )
        self._dimension_cache["referees"].add(referee_id)

    def _upsert_position(self, payload: dict[str, Any] | None) -> None:
        if not payload:
            return
        raw_position_id = payload.get("id")
        if raw_position_id is None:
            raw_position_id = payload.get("position_id")
        if raw_position_id is None:
            return
        position_id = int(raw_position_id)
        if position_id in self._dimension_cache["positions"]:
            return
        position_name = payload.get("name") or payload.get("position") or "Unknown"
        insert_ignore_rows(
            self.session,
            Position.__table__,
            [{"position_id": position_id, "position_name": position_name}],
            ["position_id"],
        )
        self._dimension_cache["positions"].add(position_id)

    def _upsert_event_type(self, payload: dict[str, Any] | None) -> None:
        if not payload or not payload.get("id"):
            return
        value_id = payload["id"]
        if value_id in self._dimension_cache["event_types"]:
            return
        insert_ignore_rows(
            self.session,
            EventType.__table__,
            [{"id": value_id, "name": payload.get("name")}],
            ["id"],
        )
        self._dimension_cache["event_types"].add(value_id)

    def _upsert_play_pattern(self, payload: dict[str, Any] | None) -> None:
        if not payload or not payload.get("id"):
            return
        value_id = payload["id"]
        if value_id in self._dimension_cache["play_patterns"]:
            return
        insert_ignore_rows(
            self.session,
            PlayPattern.__table__,
            [{"id": value_id, "name": payload.get("name")}],
            ["id"],
        )
        self._dimension_cache["play_patterns"].add(value_id)

    def _replace_match_managers(
        self,
        match_id: int,
        team_id: int | None,
        managers: list[dict[str, Any]],
        manager_role: str,
    ) -> None:
        if not team_id:
            return
        self.session.execute(
            delete(MatchManager).where(
                MatchManager.match_id == match_id,
                MatchManager.team_id == team_id,
                MatchManager.manager_role == manager_role,
            )
        )
        rows: list[dict[str, Any]] = []
        for sort_order, manager_payload in enumerate(managers, start=1):
            self._upsert_manager(manager_payload)
            rows.append(
                {
                    "match_id": match_id,
                    "team_id": team_id,
                    "manager_id": manager_payload.get("id"),
                    "manager_role": manager_role,
                    "sort_order": sort_order,
                }
            )
        insert_ignore_rows(
            self.session,
            MatchManager.__table__,
            rows,
            ["match_id", "team_id", "manager_id", "manager_role"],
        )

    def _upsert_event_dimensions(self, item: dict[str, Any]) -> None:
        self._upsert_event_type(item.get("type"))
        self._upsert_play_pattern(item.get("play_pattern"))
        self._upsert_team(item.get("team"))
        self._upsert_team(item.get("possession_team"))
        self._upsert_player(item.get("player"))
        self._upsert_position(item.get("position"))

        tactics = item.get("tactics") or {}
        for tactic_player in tactics.get("lineup", []):
            self._upsert_player(tactic_player.get("player"))
            self._upsert_position(tactic_player.get("position"))

        shot = item.get("shot") or {}
        freeze_frames = shot.get("freeze_frame", [])
        for frame in freeze_frames:
            self._upsert_player(frame.get("player"))
            self._upsert_position(frame.get("position"))

    def _build_event_row(self, match_id: int, item: dict[str, Any]) -> dict[str, Any]:
        x, y, z = unpack_location(item.get("location"))
        payload = keep_remaining(
            item,
            {
                "id",
                "index",
                "period",
                "timestamp",
                "minute",
                "second",
                "type",
                "possession",
                "possession_team",
                "play_pattern",
                "team",
                "player",
                "position",
                "location",
                "duration",
                "under_pressure",
                "off_camera",
                "out",
                "counterpress",
                "related_events",
            },
        )
        if isinstance(payload.get("shot"), dict):
            payload["shot"] = keep_remaining(payload["shot"], {"freeze_frame"})

        return {
            "id": item["id"],
            "match_id": match_id,
            "index": item.get("index"),
            "period": item.get("period"),
            "timestamp": item.get("timestamp"),
            "minute": item.get("minute"),
            "second": item.get("second"),
            "possession": item.get("possession"),
            "possession_team_id": dig(item, "possession_team", "id"),
            "play_pattern_id": dig(item, "play_pattern", "id"),
            "team_id": dig(item, "team", "id"),
            "player_id": dig(item, "player", "id"),
            "position_id": dig(item, "position", "id"),
            "type_id": dig(item, "type", "id"),
            "location_x": x,
            "location_y": y,
            "location_z": z,
            "duration": item.get("duration"),
            "under_pressure": item.get("under_pressure"),
            "off_camera": item.get("off_camera"),
            "out": item.get("out"),
            "counterpress": item.get("counterpress"),
            "event_data": payload or None,
        }

    def _build_related_event_rows(self, event_id: str, related_events: list[str]) -> list[dict[str, Any]]:
        return [{"event_id": event_id, "related_event_id": related_id} for related_id in related_events]

    def _build_event_freeze_frame_rows(self, event_id: str, item: dict[str, Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        shot = item.get("shot") or {}
        for sort_order, frame in enumerate(shot.get("freeze_frame", []), start=1):
            player_obj = frame.get("player")
            position_obj = frame.get("position")
            x, y, _ = unpack_location(frame.get("location"))
            rows.append(
                {
                    "event_id": event_id,
                    "sort_order": sort_order,
                    "player_id": player_obj.get("id") if player_obj else None,
                    "position_id": position_obj.get("id") if position_obj else None,
                    "teammate": frame.get("teammate"),
                    "actor": frame.get("actor"),
                    "keeper": frame.get("keeper"),
                    "location_x": x,
                    "location_y": y,
                    "extra_data": keep_remaining(
                        frame,
                        {"player", "position", "teammate", "actor", "keeper", "location"},
                    ),
                }
            )
        return rows

    def _handle_error(self, source: Path, exc: Exception) -> None:
        message = f"{source}: {exc}"
        self.stats.errors.append(message)
        self.session.rollback()
        self._reset_dimension_cache()
        self._prime_dimension_cache()
        logger.exception("Import error for %s", source)
        if self.options.strict:
            raise exc

    def _commit_if_needed(self) -> None:
        if self.options.commit_each_file:
            self.session.commit()

    def _prime_dimension_cache(self) -> None:
        loaders: dict[str, Any] = {
            "countries": Country.id,
            "teams": Team.id,
            "players": Player.id,
            "managers": Manager.id,
            "positions": Position.id,
            "event_types": EventType.id,
            "play_patterns": PlayPattern.id,
            "competition_stages": CompetitionStage.id,
            "stadiums": Stadium.id,
            "referees": Referee.id,
            "competitions": Competition.id,
            "seasons": Season.id,
        }
        for cache_name, column in loaders.items():
            self._dimension_cache[cache_name] = set(self.session.scalars(select(column)).all())

    def _reset_dimension_cache(self) -> None:
        for cache_name in self._dimension_cache:
            self._dimension_cache[cache_name].clear()

    def _run_with_retries(self, source: Path, importer) -> None:
        attempt = 0
        while True:
            try:
                importer(source)
                return
            except Exception as exc:  # noqa: BLE001
                self.session.rollback()
                self._reset_dimension_cache()
                self._prime_dimension_cache()
                if self._is_retryable_error(exc) and attempt < self.options.max_retries:
                    attempt += 1
                    backoff_seconds = min(2.0, 0.25 * attempt)
                    logger.warning(
                        "Retrying %s after retryable error (%s/%s): %s",
                        source.name,
                        attempt,
                        self.options.max_retries,
                        exc,
                    )
                    time_module.sleep(backoff_seconds)
                    continue
                self._handle_error(source, exc)
                return

    def _is_retryable_error(self, exc: Exception) -> bool:
        if not isinstance(exc, DBAPIError):
            return False
        sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
        return sqlstate in {"40P01", "40001"}

    def _sharded_paths(self, paths: list[Path]) -> list[Path]:
        if self.options.shard_count <= 1:
            return paths
        return [
            path
            for index, path in enumerate(paths)
            if index % self.options.shard_count == self.options.shard_index
        ]

    def _filter_unimported_match_files(self, paths: list[Path], model_column) -> list[Path]:
        existing_match_ids = set(self.session.scalars(select(model_column).distinct()).all())
        pending_paths = [path for path in paths if int(path.stem) not in existing_match_ids]
        skipped_count = len(paths) - len(pending_paths)
        if skipped_count:
            logger.info("Skipping %s already imported files for %s.", skipped_count, model_column.table.name)
        return pending_paths


def dig(payload: dict[str, Any], *keys: str) -> Any:
    value: Any = payload
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def keep_remaining(payload: dict[str, Any], excluded: set[str]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key not in excluded}


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value)


def parse_time(value: str | None) -> time | None:
    if not value:
        return None
    return time.fromisoformat(value)


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


def unpack_location(value: list[float] | None) -> tuple[float | None, float | None, float | None]:
    if not value:
        return None, None, None
    coords = list(value) + [None, None, None]
    return coords[0], coords[1], coords[2]


def upsert_rows(
    session: Session,
    table,
    rows: list[dict[str, Any]],
    conflict_columns: list[str],
    batch_size: int = 2000,
) -> None:
    if not rows:
        return
    for batch in chunked(rows, batch_size):
        statement = pg_insert(table).values(batch)
        if conflict_columns:
            row_keys: set[str] = set()
            for row in batch:
                row_keys.update(row.keys())
            update_columns = {
                column.name: getattr(statement.excluded, column.name)
                for column in table.columns
                if column.name not in conflict_columns and column.name != "id" and column.name in row_keys
            }
            if update_columns:
                statement = statement.on_conflict_do_update(
                    index_elements=conflict_columns,
                    set_=update_columns,
                )
            else:
                statement = statement.on_conflict_do_nothing(index_elements=conflict_columns)
        session.execute(statement)


def insert_ignore_rows(
    session: Session,
    table,
    rows: list[dict[str, Any]],
    conflict_columns: list[str],
    batch_size: int = 2000,
) -> None:
    if not rows:
        return
    for batch in chunked(rows, batch_size):
        statement = pg_insert(table).values(batch)
        if conflict_columns:
            statement = statement.on_conflict_do_nothing(index_elements=conflict_columns)
        else:
            statement = statement.on_conflict_do_nothing()
        session.execute(statement)


def upsert_row_returning_id(
    session: Session,
    table,
    row: dict[str, Any],
    conflict_columns: list[str],
) -> int:
    statement = pg_insert(table).values(row)
    update_columns = {
        column.name: getattr(statement.excluded, column.name)
        for column in table.columns
        if column.name not in conflict_columns and column.name != "id"
    }
    statement = statement.on_conflict_do_update(index_elements=conflict_columns, set_=update_columns)
    statement = statement.returning(table.c.id)
    return int(session.execute(statement).scalar_one())


def chunked(rows: list[dict[str, Any]], batch_size: int) -> list[list[dict[str, Any]]]:
    return [rows[index : index + batch_size] for index in range(0, len(rows), batch_size)]
