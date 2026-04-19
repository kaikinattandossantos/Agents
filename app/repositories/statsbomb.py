from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.models import (
    Competition,
    CompetitionSeason,
    Country,
    Event,
    EventType,
    Match,
    MatchLineupPlayer,
    MatchLineupPlayerCard,
    MatchLineupPlayerPosition,
    PlayPattern,
    Player,
    Position,
    Season,
    Team,
)


class StatsBombRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def ping(self) -> bool:
        return self.session.execute(select(1)).scalar_one() == 1

    def list_competitions(
        self,
        *,
        competition_id: int | None,
        season_id: int | None,
        limit: int,
        offset: int,
    ) -> tuple[list[dict], int]:
        query = (
            select(
                Competition.id.label("competition_id"),
                Competition.competition_name,
                Competition.country_name,
                Competition.competition_gender,
                Competition.competition_international,
                Competition.competition_youth,
                Season.id.label("season_id"),
                Season.season_name,
                CompetitionSeason.match_updated,
                CompetitionSeason.match_updated_360,
                CompetitionSeason.match_available,
                CompetitionSeason.match_available_360,
            )
            .join(CompetitionSeason, CompetitionSeason.competition_id == Competition.id)
            .join(Season, Season.id == CompetitionSeason.season_id)
            .order_by(Competition.id, Season.id)
        )
        if competition_id is not None:
            query = query.where(Competition.id == competition_id)
        if season_id is not None:
            query = query.where(Season.id == season_id)

        total = self.session.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        rows = self.session.execute(query.limit(limit).offset(offset)).mappings().all()
        return [dict(row) for row in rows], int(total)

    def list_matches(
        self,
        *,
        competition_id: int | None,
        season_id: int | None,
        team_id: int | None,
        limit: int,
        offset: int,
    ) -> tuple[list[dict], int]:
        home_team = aliased(Team)
        away_team = aliased(Team)
        query = (
            select(
                Match.id.label("match_id"),
                Match.match_date,
                Match.kick_off,
                Match.competition_id,
                Match.season_id,
                Match.home_team_id,
                home_team.team_name.label("home_team_name"),
                Match.away_team_id,
                away_team.team_name.label("away_team_name"),
                Match.home_score,
                Match.away_score,
                Match.match_status,
                Match.match_status_360,
                Match.match_week,
            )
            .join(home_team, home_team.id == Match.home_team_id)
            .join(away_team, away_team.id == Match.away_team_id)
            .order_by(Match.match_date.desc().nullslast(), Match.id.desc())
        )
        if competition_id is not None:
            query = query.where(Match.competition_id == competition_id)
        if season_id is not None:
            query = query.where(Match.season_id == season_id)
        if team_id is not None:
            query = query.where(or_(Match.home_team_id == team_id, Match.away_team_id == team_id))

        total = self.session.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        rows = self.session.execute(query.limit(limit).offset(offset)).mappings().all()
        return [dict(row) for row in rows], int(total)

    def get_match(self, match_id: int) -> dict | None:
        home_team = aliased(Team)
        away_team = aliased(Team)
        query = (
            select(
                Match.id.label("match_id"),
                Match.match_date,
                Match.kick_off,
                Match.competition_id,
                Match.season_id,
                Match.competition_stage_id,
                Match.home_team_id,
                home_team.team_name.label("home_team_name"),
                Match.away_team_id,
                away_team.team_name.label("away_team_name"),
                Match.home_score,
                Match.away_score,
                Match.match_status,
                Match.match_status_360,
                Match.match_week,
                Match.last_updated,
                Match.last_updated_360,
                Match.stadium_id,
                Match.referee_id,
                Match.metadata_json.label("metadata"),
            )
            .join(home_team, home_team.id == Match.home_team_id)
            .join(away_team, away_team.id == Match.away_team_id)
            .where(Match.id == match_id)
        )
        row = self.session.execute(query).mappings().first()
        return dict(row) if row else None

    def list_match_events(
        self,
        match_id: int,
        *,
        team_id: int | None,
        player_id: int | None,
        type_id: int | None,
        limit: int,
        offset: int,
    ) -> tuple[list[dict], int]:
        query = (
            select(
                Event.id.label("event_id"),
                Event.match_id,
                Event.index,
                Event.period,
                Event.timestamp,
                Event.minute,
                Event.second,
                Event.possession,
                Event.team_id,
                Team.team_name,
                Event.player_id,
                Player.player_name,
                Event.type_id,
                EventType.name.label("type_name"),
                Event.play_pattern_id,
                PlayPattern.name.label("play_pattern_name"),
                Event.position_id,
                Position.position_name,
                Event.location_x,
                Event.location_y,
                Event.location_z,
                Event.duration,
                Event.under_pressure,
                Event.off_camera,
                Event.out,
                Event.counterpress,
                Event.event_data,
            )
            .join(Team, Team.id == Event.team_id, isouter=True)
            .join(Player, Player.id == Event.player_id, isouter=True)
            .join(EventType, EventType.id == Event.type_id, isouter=True)
            .join(PlayPattern, PlayPattern.id == Event.play_pattern_id, isouter=True)
            .join(Position, Position.id == Event.position_id, isouter=True)
            .where(Event.match_id == match_id)
            .order_by(Event.index.asc().nullsfirst(), Event.id.asc())
        )
        if team_id is not None:
            query = query.where(Event.team_id == team_id)
        if player_id is not None:
            query = query.where(Event.player_id == player_id)
        if type_id is not None:
            query = query.where(Event.type_id == type_id)

        total = self.session.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        rows = self.session.execute(query.limit(limit).offset(offset)).mappings().all()
        return [dict(row) for row in rows], int(total)

    def get_event(self, event_id: str) -> dict | None:
        query = (
            select(
                Event.id.label("event_id"),
                Event.match_id,
                Event.index,
                Event.period,
                Event.timestamp,
                Event.minute,
                Event.second,
                Event.possession,
                Event.possession_team_id,
                Event.play_pattern_id,
                PlayPattern.name.label("play_pattern_name"),
                Event.team_id,
                Team.team_name,
                Event.player_id,
                Player.player_name,
                Event.position_id,
                Position.position_name,
                Event.type_id,
                EventType.name.label("type_name"),
                Event.location_x,
                Event.location_y,
                Event.location_z,
                Event.duration,
                Event.under_pressure,
                Event.off_camera,
                Event.out,
                Event.counterpress,
                Event.event_data,
            )
            .join(Team, Team.id == Event.team_id, isouter=True)
            .join(Player, Player.id == Event.player_id, isouter=True)
            .join(Position, Position.id == Event.position_id, isouter=True)
            .join(EventType, EventType.id == Event.type_id, isouter=True)
            .join(PlayPattern, PlayPattern.id == Event.play_pattern_id, isouter=True)
            .where(Event.id == event_id)
        )
        row = self.session.execute(query).mappings().first()
        return dict(row) if row else None

    def get_player(self, player_id: int) -> dict | None:
        query = (
            select(
                Player.id.label("player_id"),
                Player.player_name,
                Player.player_nickname,
                Player.country_id,
                Country.name.label("country_name"),
            )
            .join(Country, Country.id == Player.country_id, isouter=True)
            .where(Player.id == player_id)
        )
        row = self.session.execute(query).mappings().first()
        return dict(row) if row else None

    def get_team(self, team_id: int) -> dict | None:
        query = (
            select(
                Team.id.label("team_id"),
                Team.team_name,
                Team.team_gender,
                Team.team_group,
                Team.country_id,
                Country.name.label("country_name"),
            )
            .join(Country, Country.id == Team.country_id, isouter=True)
            .where(Team.id == team_id)
        )
        row = self.session.execute(query).mappings().first()
        return dict(row) if row else None

    def list_player_matches(self, player_id: int, *, limit: int, offset: int) -> tuple[list[dict], int]:
        home_team = aliased(Team)
        away_team = aliased(Team)
        query = (
            select(
                Match.id.label("match_id"),
                Match.match_date,
                Match.kick_off,
                Match.competition_id,
                Match.season_id,
                Match.home_team_id,
                home_team.team_name.label("home_team_name"),
                Match.away_team_id,
                away_team.team_name.label("away_team_name"),
                Match.home_score,
                Match.away_score,
            )
            .join(MatchLineupPlayer, MatchLineupPlayer.match_id == Match.id)
            .join(home_team, home_team.id == Match.home_team_id)
            .join(away_team, away_team.id == Match.away_team_id)
            .where(MatchLineupPlayer.player_id == player_id)
            .distinct()
            .order_by(Match.match_date.desc().nullslast(), Match.id.desc())
        )
        total = self.session.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        rows = self.session.execute(query.limit(limit).offset(offset)).mappings().all()
        return [dict(row) for row in rows], int(total)

    def get_match_lineups(self, match_id: int) -> list[dict]:
        players_query = (
            select(
                MatchLineupPlayer.id.label("lineup_player_id"),
                MatchLineupPlayer.match_id,
                MatchLineupPlayer.team_id,
                MatchLineupPlayer.player_id,
                Player.player_name,
                MatchLineupPlayer.player_nickname,
                MatchLineupPlayer.jersey_number,
                MatchLineupPlayer.lineup_order,
                Country.name.label("country_name"),
            )
            .join(Player, Player.id == MatchLineupPlayer.player_id)
            .join(Country, Country.id == MatchLineupPlayer.country_id, isouter=True)
            .where(MatchLineupPlayer.match_id == match_id)
            .order_by(MatchLineupPlayer.team_id, MatchLineupPlayer.lineup_order.asc().nullsfirst())
        )
        player_rows = self.session.execute(players_query).mappings().all()
        if not player_rows:
            return []

        lineup_player_ids = [row["lineup_player_id"] for row in player_rows]
        position_rows = self.session.execute(
            select(
                MatchLineupPlayerPosition.lineup_player_id,
                MatchLineupPlayerPosition.sort_order,
                MatchLineupPlayerPosition.position_id,
                Position.position_name,
                MatchLineupPlayerPosition.from_time,
                MatchLineupPlayerPosition.to_time,
                MatchLineupPlayerPosition.from_period,
                MatchLineupPlayerPosition.to_period,
                MatchLineupPlayerPosition.start_reason,
                MatchLineupPlayerPosition.end_reason,
            )
            .join(Position, Position.id == MatchLineupPlayerPosition.position_id, isouter=True)
            .where(MatchLineupPlayerPosition.lineup_player_id.in_(lineup_player_ids))
            .order_by(
                MatchLineupPlayerPosition.lineup_player_id,
                MatchLineupPlayerPosition.sort_order.asc().nullsfirst(),
            )
        ).mappings().all()
        card_rows = self.session.execute(
            select(
                MatchLineupPlayerCard.lineup_player_id,
                MatchLineupPlayerCard.sort_order,
                MatchLineupPlayerCard.card_time,
                MatchLineupPlayerCard.card_type,
                MatchLineupPlayerCard.reason,
                MatchLineupPlayerCard.period,
            )
            .where(MatchLineupPlayerCard.lineup_player_id.in_(lineup_player_ids))
            .order_by(MatchLineupPlayerCard.lineup_player_id, MatchLineupPlayerCard.sort_order.asc())
        ).mappings().all()

        positions_by_player: dict[int, list[dict]] = {}
        for row in position_rows:
            positions_by_player.setdefault(row["lineup_player_id"], []).append(dict(row))

        cards_by_player: dict[int, list[dict]] = {}
        for row in card_rows:
            cards_by_player.setdefault(row["lineup_player_id"], []).append(dict(row))

        grouped: dict[int, dict] = {}
        for row in player_rows:
            team_id = row["team_id"]
            team_bucket = grouped.setdefault(
                team_id,
                {
                    "team_id": team_id,
                    "players": [],
                },
            )
            player_payload = dict(row)
            player_payload["positions"] = positions_by_player.get(row["lineup_player_id"], [])
            player_payload["cards"] = cards_by_player.get(row["lineup_player_id"], [])
            team_bucket["players"].append(player_payload)

        team_names = dict(
            self.session.execute(select(Team.id, Team.team_name).where(Team.id.in_(grouped.keys()))).all()
        )
        for team_id, team_bucket in grouped.items():
            team_bucket["team_name"] = team_names.get(team_id)
        return list(grouped.values())
