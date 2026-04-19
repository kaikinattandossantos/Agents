from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any
import unicodedata

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Event, Match, Player, Team


@dataclass(slots=True)
class TeamBaseline:
    local_team_id: int | None
    local_team_name: str | None
    match_sample: int
    avg_goals_for: float | None
    avg_goals_against: float | None
    avg_shots_for: float | None
    avg_shots_against: float | None
    avg_xg_for: float | None
    avg_xg_against: float | None
    avg_progressive_actions: float | None
    avg_pressures: float | None
    avg_ball_recoveries: float | None
    avg_cards: float | None
    avg_substitutions: float | None
    win_rate: float | None
    baseline_note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "local_team_id": self.local_team_id,
            "local_team_name": self.local_team_name,
            "match_sample": self.match_sample,
            "avg_goals_for": self.avg_goals_for,
            "avg_goals_against": self.avg_goals_against,
            "avg_shots_for": self.avg_shots_for,
            "avg_shots_against": self.avg_shots_against,
            "avg_xg_for": self.avg_xg_for,
            "avg_xg_against": self.avg_xg_against,
            "avg_progressive_actions": self.avg_progressive_actions,
            "avg_pressures": self.avg_pressures,
            "avg_ball_recoveries": self.avg_ball_recoveries,
            "avg_cards": self.avg_cards,
            "avg_substitutions": self.avg_substitutions,
            "win_rate": self.win_rate,
            "baseline_note": self.baseline_note,
        }


@dataclass(slots=True)
class PlayerBaseline:
    local_player_id: int | None
    local_player_name: str | None
    match_sample: int
    avg_shots: float | None
    avg_xg: float | None
    avg_progressive_actions: float | None
    avg_pressures: float | None
    avg_cards: float | None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "local_player_id": self.local_player_id,
            "local_player_name": self.local_player_name,
            "match_sample": self.match_sample,
            "avg_shots": self.avg_shots,
            "avg_xg": self.avg_xg,
            "avg_progressive_actions": self.avg_progressive_actions,
            "avg_pressures": self.avg_pressures,
            "avg_cards": self.avg_cards,
            "note": self.note,
        }


class LiveAnalyticsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session
        self._team_index: list[tuple[int, str, str]] | None = None
        self._player_index: list[tuple[int, str, str]] | None = None

    def find_best_team(self, name: str) -> TeamBaseline:
        team_match = self._find_best_name_match(name, entity="team")
        if not team_match:
            return TeamBaseline(
                local_team_id=None,
                local_team_name=None,
                match_sample=0,
                avg_goals_for=None,
                avg_goals_against=None,
                avg_shots_for=None,
                avg_shots_against=None,
                avg_xg_for=None,
                avg_xg_against=None,
                avg_progressive_actions=None,
                avg_pressures=None,
                avg_ball_recoveries=None,
                avg_cards=None,
                avg_substitutions=None,
                win_rate=None,
                baseline_note="Nenhum time local com similaridade suficiente para o nome realtime.",
            )
        return self._build_team_baseline(team_match[0], team_match[1])

    def find_best_player(self, name: str) -> PlayerBaseline:
        player_match = self._find_best_name_match(name, entity="player")
        if not player_match:
            return PlayerBaseline(
                local_player_id=None,
                local_player_name=None,
                match_sample=0,
                avg_shots=None,
                avg_xg=None,
                avg_progressive_actions=None,
                avg_pressures=None,
                avg_cards=None,
                note="Nenhum jogador local com similaridade suficiente para o nome realtime.",
            )
        return self._build_player_baseline(player_match[0], player_match[1])

    def _build_team_baseline(self, team_id: int, team_name: str) -> TeamBaseline:
        match_rows = self.session.execute(
            select(
                Match.id,
                Match.home_team_id,
                Match.away_team_id,
                Match.home_score,
                Match.away_score,
            )
            .where(or_(Match.home_team_id == team_id, Match.away_team_id == team_id))
            .order_by(Match.match_date.desc().nullslast(), Match.id.desc())
            .limit(10)
        ).all()
        if not match_rows:
            return TeamBaseline(
                local_team_id=team_id,
                local_team_name=team_name,
                match_sample=0,
                avg_goals_for=None,
                avg_goals_against=None,
                avg_shots_for=None,
                avg_shots_against=None,
                avg_xg_for=None,
                avg_xg_against=None,
                avg_progressive_actions=None,
                avg_pressures=None,
                avg_ball_recoveries=None,
                avg_cards=None,
                avg_substitutions=None,
                win_rate=None,
                baseline_note="Time encontrado localmente, mas sem partidas carregadas.",
            )

        match_ids = [row[0] for row in match_rows]
        goals_for = 0.0
        goals_against = 0.0
        wins = 0.0
        for row in match_rows:
            match_id, home_team_id, away_team_id, home_score, away_score = row
            if team_id == home_team_id:
                own_goals = float(home_score or 0)
                opp_goals = float(away_score or 0)
            else:
                own_goals = float(away_score or 0)
                opp_goals = float(home_score or 0)
            goals_for += own_goals
            goals_against += opp_goals
            if own_goals > opp_goals:
                wins += 1.0

        sample = float(len(match_rows))
        return TeamBaseline(
            local_team_id=team_id,
            local_team_name=team_name,
            match_sample=int(sample),
            avg_goals_for=round(goals_for / sample, 2),
            avg_goals_against=round(goals_against / sample, 2),
            avg_shots_for=None,
            avg_shots_against=None,
            avg_xg_for=None,
            avg_xg_against=None,
            avg_progressive_actions=None,
            avg_pressures=None,
            avg_ball_recoveries=None,
            avg_cards=None,
            avg_substitutions=None,
            win_rate=round(wins / sample, 2),
            baseline_note="Baseline realtime leve: scoreline recente e win rate locais; eventos detalhados ficam para batch/offline.",
        )

    def _find_best_name_match(self, raw_name: str, *, entity: str) -> tuple[int, str, float] | None:
        normalized_target = normalize_name(raw_name)
        if not normalized_target:
            return None

        index = self._load_team_index() if entity == "team" else self._load_player_index()
        best_match: tuple[int, str, float] | None = None
        for entity_id, entity_name, normalized_name in index:
            similarity = similarity_score(normalized_target, normalized_name)
            if similarity < 0.56:
                continue
            if not best_match or similarity > best_match[2]:
                best_match = (entity_id, entity_name, similarity)
        return best_match

    def _load_team_index(self) -> list[tuple[int, str, str]]:
        if self._team_index is None:
            rows = self.session.execute(select(Team.id, Team.team_name).order_by(Team.team_name)).all()
            self._team_index = [(row[0], row[1], normalize_name(row[1])) for row in rows]
        return self._team_index

    def _load_player_index(self) -> list[tuple[int, str, str]]:
        if self._player_index is None:
            rows = self.session.execute(select(Player.id, Player.player_name).order_by(Player.player_name)).all()
            self._player_index = [(row[0], row[1], normalize_name(row[1])) for row in rows]
        return self._player_index

    def _build_player_baseline(self, player_id: int, player_name: str) -> PlayerBaseline:
        event_rows = self.session.execute(
            select(
                Event.match_id,
                Match.match_date,
                Event.location_x,
                Event.location_y,
                Event.under_pressure,
                Event.event_data,
            )
            .join(Match, Match.id == Event.match_id)
            .where(Event.player_id == player_id)
            .order_by(Match.match_date.desc().nullslast(), Match.id.desc(), Event.index.desc().nullslast())
            .limit(2500)
        ).all()
        if not event_rows:
            return PlayerBaseline(
                local_player_id=player_id,
                local_player_name=player_name,
                match_sample=0,
                avg_shots=None,
                avg_xg=None,
                avg_progressive_actions=None,
                avg_pressures=None,
                avg_cards=None,
                note="Jogador encontrado localmente, mas sem eventos carregados para baseline.",
            )

        per_match: dict[int, dict[str, float]] = {}
        for row in event_rows:
            match_id, _match_date, location_x, location_y, under_pressure, event_data = row
            if match_id not in per_match and len(per_match) >= 12:
                break
            bucket = per_match.setdefault(
                match_id,
                {
                    "shots": 0.0,
                    "xg": 0.0,
                    "progressive_actions": 0.0,
                    "pressures": 0.0,
                    "cards": 0.0,
                },
            )
            payload = event_data if isinstance(event_data, dict) else {}
            shot = payload.get("shot")
            if isinstance(shot, dict):
                bucket["shots"] += 1.0
                bucket["xg"] += coerce_stat(shot.get("statsbomb_xg"))
            if is_progressive_action(location_x, location_y, payload):
                bucket["progressive_actions"] += 1.0
            if under_pressure:
                bucket["pressures"] += 1.0
            bucket["cards"] += extract_card_weight(payload)

        sample = float(len(per_match))
        if sample <= 0:
            return PlayerBaseline(
                local_player_id=player_id,
                local_player_name=player_name,
                match_sample=0,
                avg_shots=None,
                avg_xg=None,
                avg_progressive_actions=None,
                avg_pressures=None,
                avg_cards=None,
                note="Jogador encontrado localmente, mas sem partidas suficientes para baseline.",
            )

        totals = {
            "shots": 0.0,
            "xg": 0.0,
            "progressive_actions": 0.0,
            "pressures": 0.0,
            "cards": 0.0,
        }
        for bucket in per_match.values():
            for key, value in bucket.items():
                totals[key] += value

        return PlayerBaseline(
            local_player_id=player_id,
            local_player_name=player_name,
            match_sample=int(sample),
            avg_shots=round(totals["shots"] / sample, 2),
            avg_xg=round(totals["xg"] / sample, 3),
            avg_progressive_actions=round(totals["progressive_actions"] / sample, 2),
            avg_pressures=round(totals["pressures"] / sample, 2),
            avg_cards=round(totals["cards"] / sample, 2),
            note=f"Baseline individual calculado nas ultimas {int(sample)} partidas locais com eventos.",
        )


def normalize_name(value: str | None) -> str:
    if not value:
        return ""
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    lowered = ascii_value.lower()
    stop_tokens = {
        "fc",
        "cf",
        "sc",
        "ac",
        "women",
        "wfc",
        "club",
        "the",
        "de",
        "la",
        "united",
    }
    cleaned_tokens = []
    for token in "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in lowered).split():
        if token in stop_tokens:
            continue
        cleaned_tokens.append(token)
    return " ".join(cleaned_tokens)


def similarity_score(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    if left in right or right in left:
        return 0.92
    return SequenceMatcher(None, left, right).ratio()


def coerce_stat(value: Any) -> float:
    try:
        if value is None or value == "":
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def is_progressive_action(location_x: Any, location_y: Any, payload: dict[str, Any]) -> bool:
    start_x = coerce_stat(location_x)
    start_y = coerce_stat(location_y)
    for key in ("pass", "carry"):
        event_payload = payload.get(key)
        if not isinstance(event_payload, dict):
            continue
        end_location = event_payload.get("end_location")
        if not isinstance(end_location, list) or len(end_location) < 2:
            continue
        end_x = coerce_stat(end_location[0])
        end_y = coerce_stat(end_location[1])
        x_gain = end_x - start_x
        into_box = end_x >= 102 and 18 <= end_y <= 62
        if x_gain >= 15 or (start_x < 60 and end_x >= 60 and x_gain >= 10) or into_box:
            return True
    return False


def extract_card_weight(payload: dict[str, Any]) -> float:
    bad_behaviour = payload.get("bad_behaviour")
    if isinstance(bad_behaviour, dict):
        card_name = str((bad_behaviour.get("card") or {}).get("name") or "").lower()
        if "red" in card_name:
            return 1.0
        if "yellow" in card_name:
            return 0.5

    foul_committed = payload.get("foul_committed")
    if isinstance(foul_committed, dict):
        card_name = str((foul_committed.get("card") or {}).get("name") or "").lower()
        if "red" in card_name:
            return 1.0
        if "yellow" in card_name:
            return 0.5

    return 0.0
