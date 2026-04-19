from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
import datetime as dt
from functools import lru_cache
import json
import math
from pathlib import Path
import pickle
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Event, Match
from app.repositories.live import PlayerBaseline, coerce_stat, is_progressive_action
from app.schemas.live import LiveIncidentRead


LIVE_PLAYER_FORM_FEATURE_ORDER = [
    "minute",
    "score_diff",
    "xg_gap",
    "recent_focus_count",
    "focus_player_recent_mentions",
    "focus_on_target",
    "focus_off_target",
    "focus_dangerous_attacks",
    "focus_possession",
    "attack_share",
    "player_avg_shots",
    "player_avg_xg",
    "player_avg_progressive_actions",
    "player_avg_pressures",
    "player_avg_cards",
    "completeness",
]


@dataclass(slots=True)
class PlayerFormEvent:
    match_id: int
    match_date: dt.date | None
    team_id: int | None
    player_id: int | None
    minute: int
    second: int
    location_x: float | None
    location_y: float | None
    under_pressure: bool | None
    event_data: dict[str, Any] | None
    event_index: int | None = None

    @property
    def clock_seconds(self) -> int:
        return max(0, self.minute) * 60 + max(0, self.second)


@dataclass(slots=True)
class PlayerFormSnapshotRow:
    match_id: int
    match_date: dt.date | None
    team_id: int
    player_id: int
    snapshot_second: int
    player_events_last_2m: float
    player_events_last_5m: float
    player_progressive_actions_last_5m: float
    player_shots_last_5m: float
    player_xg_last_5m: float
    player_touch_share_last_5m: float
    minute: float
    score_diff: float
    xg_gap: float
    recent_focus_count: float
    focus_player_recent_mentions: float
    focus_on_target: float
    focus_off_target: float
    focus_dangerous_attacks: float
    focus_possession: float
    attack_share: float
    player_avg_shots: float
    player_avg_xg: float
    player_avg_progressive_actions: float
    player_avg_pressures: float
    player_avg_cards: float
    completeness: float
    teacher_form_score: float
    teacher_form_confidence: float
    future_form_score: float
    above_form_baseline: int

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if isinstance(self.match_date, dt.date):
            payload["match_date"] = self.match_date.isoformat()
        return payload

    def feature_dict(self) -> dict[str, float]:
        return {name: float(getattr(self, name)) for name in LIVE_PLAYER_FORM_FEATURE_ORDER}


@dataclass(slots=True)
class PlayerFormIndexModelBundle:
    model: Any
    feature_order: list[str]
    model_version: str
    trained_at: str
    metrics: dict[str, float]


@dataclass(slots=True)
class PlayerFormIndexPrediction:
    score: float
    confidence: float
    signals: list[str]
    source: str = "ml"


def build_live_player_form_features(state: dict[str, Any]) -> dict[str, float]:
    focus_player: PlayerBaseline | None = state.get("focus_player_profile")
    focus_stats = state.get("focus_stats") or {}
    recent_incidents: list[LiveIncidentRead] = state.get("recent_incidents") or []
    focus_team_name = state.get("focus_team_name")
    focus_attack_intensity = safe_number(state.get("focus_attack_intensity"))
    opponent_attack_intensity = safe_number(state.get("opponent_attack_intensity"))

    return {
        "minute": safe_number(state.get("minute")),
        "score_diff": safe_number(state.get("score_diff")),
        "xg_gap": safe_number(state.get("focus_live_xg_proxy")) - safe_number(state.get("opponent_live_xg_proxy")),
        "recent_focus_count": float(sum(1 for item in recent_incidents if item.team_name == focus_team_name)),
        "focus_player_recent_mentions": safe_number(state.get("focus_player_recent_mentions")),
        "focus_on_target": safe_number(focus_stats.get("on_target")),
        "focus_off_target": safe_number(focus_stats.get("off_target")),
        "focus_dangerous_attacks": safe_number(focus_stats.get("dangerous_attacks")),
        "focus_possession": safe_number(focus_stats.get("possession_rt")),
        "attack_share": safe_share(
            focus_attack_intensity,
            focus_attack_intensity + opponent_attack_intensity,
        ),
        "player_avg_shots": safe_number(focus_player.avg_shots if focus_player else None),
        "player_avg_xg": safe_number(focus_player.avg_xg if focus_player else None),
        "player_avg_progressive_actions": safe_number(focus_player.avg_progressive_actions if focus_player else None),
        "player_avg_pressures": safe_number(focus_player.avg_pressures if focus_player else None),
        "player_avg_cards": safe_number(focus_player.avg_cards if focus_player else None),
        "completeness": safe_number(state.get("completeness")),
    }


def build_player_form_events_from_session(
    session: Session,
    *,
    limit_matches: int | None = None,
) -> list[PlayerFormEvent]:
    match_ids: list[int] | None = None
    if limit_matches:
        match_rows = session.execute(
            select(Match.id)
            .order_by(Match.match_date.desc().nullslast(), Match.id.desc())
            .limit(limit_matches)
        ).all()
        match_ids = [row[0] for row in match_rows]
        if not match_ids:
            return []

    query = (
        select(
            Event.match_id,
            Match.match_date,
            Event.team_id,
            Event.player_id,
            Event.minute,
            Event.second,
            Event.location_x,
            Event.location_y,
            Event.under_pressure,
            Event.event_data,
            Event.index,
        )
        .join(Match, Match.id == Event.match_id)
        .where(
            Event.team_id.is_not(None),
            Event.player_id.is_not(None),
            Event.minute.is_not(None),
        )
        .order_by(
            Match.match_date.asc().nullsfirst(),
            Event.match_id.asc(),
            Event.period.asc().nullsfirst(),
            Event.minute.asc(),
            Event.second.asc().nullsfirst(),
            Event.index.asc().nullsfirst(),
        )
    )
    if match_ids:
        query = query.where(Event.match_id.in_(match_ids))
    rows = session.execute(query).all()
    events: list[PlayerFormEvent] = []
    for row in rows:
        events.append(
            PlayerFormEvent(
                match_id=row[0],
                match_date=row[1],
                team_id=row[2],
                player_id=row[3],
                minute=int(row[4] or 0),
                second=int(row[5] or 0),
                location_x=coerce_stat(row[6]) if row[6] is not None else None,
                location_y=coerce_stat(row[7]) if row[7] is not None else None,
                under_pressure=row[8],
                event_data=row[9] if isinstance(row[9], dict) else None,
                event_index=row[10],
            )
        )
    return events


def build_player_form_training_rows(
    events: list[PlayerFormEvent],
    *,
    player_baselines: dict[int, PlayerBaseline] | None = None,
    horizon_seconds: int = 300,
    sample_every_n_events: int = 2,
) -> list[PlayerFormSnapshotRow]:
    if not events:
        return []
    baselines = player_baselines or build_player_baseline_map(events)
    by_match: dict[int, list[PlayerFormEvent]] = defaultdict(list)
    for event in sorted(events, key=lambda item: (item.match_id, item.clock_seconds, item.event_index or 0)):
        by_match[event.match_id].append(event)

    rows: list[PlayerFormSnapshotRow] = []
    for match_events in by_match.values():
        for index, event in enumerate(match_events):
            if event.player_id is None or event.team_id is None:
                continue
            if sample_every_n_events > 1 and index % sample_every_n_events != 0:
                continue

            current_second = event.clock_seconds
            player_baseline = baselines.get(event.player_id) or PlayerBaseline(
                local_player_id=event.player_id,
                local_player_name=None,
                match_sample=0,
                avg_shots=0.0,
                avg_xg=0.0,
                avg_progressive_actions=0.0,
                avg_pressures=0.0,
                avg_cards=0.0,
                note=None,
            )
            player_window_2m = [
                item for item in match_events
                if item.team_id == event.team_id and item.player_id == event.player_id and 0 <= current_second - item.clock_seconds <= 120
            ]
            player_window_5m = [
                item for item in match_events
                if item.team_id == event.team_id and item.player_id == event.player_id and 0 <= current_second - item.clock_seconds <= 300
            ]
            team_window_5m = [
                item for item in match_events
                if item.team_id == event.team_id and 0 <= current_second - item.clock_seconds <= 300
            ]
            opponent_window_5m = [
                item for item in match_events
                if item.team_id != event.team_id and 0 <= current_second - item.clock_seconds <= 300
            ]
            future_player_window = [
                item for item in match_events
                if item.team_id == event.team_id and item.player_id == event.player_id and 0 < item.clock_seconds - current_second <= horizon_seconds
            ]
            future_team_window = [
                item for item in match_events
                if item.team_id == event.team_id and 0 < item.clock_seconds - current_second <= horizon_seconds
            ]

            if not team_window_5m:
                continue

            team_xg = sum(event_xg(item.event_data) for item in team_window_5m)
            opponent_xg = sum(event_xg(item.event_data) for item in opponent_window_5m)
            player_progressive_actions = float(sum(is_progressive_event(item) for item in player_window_5m))
            player_shots = float(sum(has_shot(item.event_data) for item in player_window_5m))
            player_xg = float(sum(event_xg(item.event_data) for item in player_window_5m))
            focus_on_target = float(sum(is_on_target_shot(item.event_data) for item in team_window_5m))
            focus_off_target = float(sum(is_off_target_shot(item.event_data) for item in team_window_5m))
            team_progressive_actions = float(sum(is_progressive_event(item) for item in team_window_5m))
            opponent_progressive_actions = float(sum(is_progressive_event(item) for item in opponent_window_5m))
            team_box_entries = float(sum(is_box_entry(item) for item in team_window_5m))
            dangerous_proxy = team_progressive_actions + team_box_entries * 1.5 + focus_on_target * 2.0
            opponent_dangerous_proxy = opponent_progressive_actions + float(sum(is_box_entry(item) for item in opponent_window_5m)) * 1.5
            score_diff = infer_score_diff(match_events, event.team_id, current_second)
            completeness = 0.9 if player_baseline.match_sample else 0.58

            features = {
                "minute": float(event.minute),
                "score_diff": float(score_diff),
                "xg_gap": team_xg - opponent_xg,
                "recent_focus_count": float(len(team_window_5m)),
                "focus_player_recent_mentions": float(len(player_window_5m)),
                "focus_on_target": focus_on_target,
                "focus_off_target": focus_off_target,
                "focus_dangerous_attacks": dangerous_proxy,
                "focus_possession": safe_share(float(len(team_window_5m)), float(len(team_window_5m) + len(opponent_window_5m))) * 100.0,
                "attack_share": safe_share(dangerous_proxy, dangerous_proxy + opponent_dangerous_proxy),
                "player_avg_shots": safe_number(player_baseline.avg_shots),
                "player_avg_xg": safe_number(player_baseline.avg_xg),
                "player_avg_progressive_actions": safe_number(player_baseline.avg_progressive_actions),
                "player_avg_pressures": safe_number(player_baseline.avg_pressures),
                "player_avg_cards": safe_number(player_baseline.avg_cards),
                "completeness": completeness,
            }
            teacher_score, teacher_confidence = teacher_player_form_score(features, has_focus_player=player_baseline.match_sample > 0)
            future_form_score = compute_future_form_score(
                future_player_window=future_player_window,
                future_team_window=future_team_window,
                player_baseline=player_baseline,
            )

            rows.append(
                PlayerFormSnapshotRow(
                    match_id=event.match_id,
                    match_date=event.match_date,
                    team_id=int(event.team_id),
                    player_id=int(event.player_id),
                    snapshot_second=current_second,
                    player_events_last_2m=float(len(player_window_2m)),
                    player_events_last_5m=float(len(player_window_5m)),
                    player_progressive_actions_last_5m=player_progressive_actions,
                    player_shots_last_5m=player_shots,
                    player_xg_last_5m=round(player_xg, 4),
                    player_touch_share_last_5m=round(
                        safe_share(float(len(player_window_5m)), float(len(team_window_5m))),
                        4,
                    ),
                    minute=features["minute"],
                    score_diff=features["score_diff"],
                    xg_gap=round(features["xg_gap"], 4),
                    recent_focus_count=features["recent_focus_count"],
                    focus_player_recent_mentions=features["focus_player_recent_mentions"],
                    focus_on_target=features["focus_on_target"],
                    focus_off_target=features["focus_off_target"],
                    focus_dangerous_attacks=round(features["focus_dangerous_attacks"], 4),
                    focus_possession=round(features["focus_possession"], 4),
                    attack_share=round(features["attack_share"], 4),
                    player_avg_shots=features["player_avg_shots"],
                    player_avg_xg=features["player_avg_xg"],
                    player_avg_progressive_actions=features["player_avg_progressive_actions"],
                    player_avg_pressures=features["player_avg_pressures"],
                    player_avg_cards=features["player_avg_cards"],
                    completeness=features["completeness"],
                    teacher_form_score=teacher_score,
                    teacher_form_confidence=teacher_confidence,
                    future_form_score=future_form_score,
                    above_form_baseline=1 if future_form_score > 50.0 else 0,
                )
            )
    return rows


def train_player_form_index_model(
    rows: list[PlayerFormSnapshotRow],
    *,
    output_path: Path | None = None,
) -> dict[str, Any]:
    if len(rows) < 20:
        raise ValueError("Sao necessarios ao menos 20 snapshots para treinar o player_form_index.")
    try:
        from sklearn.ensemble import HistGradientBoostingRegressor
    except ImportError as exc:
        raise RuntimeError(
            "scikit-learn nao esta instalado. Rode `pip install -e .` apos adicionar as dependencias de ML."
        ) from exc

    ordered_rows = sorted(
        rows,
        key=lambda item: (
            item.match_date or dt.date.min,
            item.match_id,
            item.snapshot_second,
            item.player_id,
        ),
    )
    split_index = max(1, int(len(ordered_rows) * 0.8))
    if split_index >= len(ordered_rows):
        split_index = len(ordered_rows) - 1
    train_rows = ordered_rows[:split_index]
    valid_rows = ordered_rows[split_index:]

    train_x = [[row.feature_dict()[name] for name in LIVE_PLAYER_FORM_FEATURE_ORDER] for row in train_rows]
    train_y = [row.future_form_score for row in train_rows]
    valid_x = [[row.feature_dict()[name] for name in LIVE_PLAYER_FORM_FEATURE_ORDER] for row in valid_rows]
    valid_y = [row.future_form_score for row in valid_rows]
    teacher_valid_y = [row.teacher_form_score for row in valid_rows]

    model = HistGradientBoostingRegressor(
        max_depth=6,
        learning_rate=0.06,
        max_iter=250,
        random_state=42,
    )
    model.fit(train_x, train_y)
    predictions = [float(value) for value in model.predict(valid_x)]
    metrics = {
        "mae": round(mean_absolute_error(valid_y, predictions), 4),
        "rmse": round(root_mean_squared_error(valid_y, predictions), 4),
        "teacher_mae": round(mean_absolute_error(valid_y, teacher_valid_y), 4),
        "row_count": float(len(rows)),
        "validation_rows": float(len(valid_rows)),
    }

    bundle = PlayerFormIndexModelBundle(
        model=model,
        feature_order=list(LIVE_PLAYER_FORM_FEATURE_ORDER),
        model_version="player_form_index_hgbr_v1",
        trained_at=dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        metrics=metrics,
    )
    artifact_path = output_path or default_player_form_index_artifact_path()
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    with artifact_path.open("wb") as handle:
        pickle.dump(bundle, handle)
    with artifact_path.with_suffix(".metrics.json").open("w", encoding="utf-8") as handle:
        json.dump(
            {
                "feature_order": bundle.feature_order,
                "model_version": bundle.model_version,
                "trained_at": bundle.trained_at,
                "metrics": bundle.metrics,
            },
            handle,
            ensure_ascii=False,
            indent=2,
        )
    return {
        "artifact_path": str(artifact_path),
        "metrics": metrics,
    }


def score_live_player_form_index_with_bundle(
    state: dict[str, Any],
    bundle: PlayerFormIndexModelBundle,
) -> PlayerFormIndexPrediction:
    features = build_live_player_form_features(state)
    row = [features.get(name, 0.0) for name in bundle.feature_order]
    prediction = safe_bounded_score(float(bundle.model.predict([row])[0]))
    focus_player = state.get("focus_player_profile")
    completeness = safe_number(state.get("completeness"))
    confidence = max(0.25, min(0.95, completeness * (0.82 if focus_player else 0.45)))
    return PlayerFormIndexPrediction(
        score=round(prediction, 1),
        confidence=round(confidence, 2),
        signals=[
            f"modelo treinado: {bundle.model_version}",
            f"xg gap live: {features['xg_gap']:.2f}",
            f"menções recentes do jogador: {int(features['focus_player_recent_mentions'])}",
            f"métrica de validação MAE: {bundle.metrics.get('mae', 0.0):.2f}",
        ],
    )


@lru_cache(maxsize=2)
def load_player_form_index_model_bundle(path: str | None = None) -> PlayerFormIndexModelBundle | None:
    artifact_path = Path(path) if path else default_player_form_index_artifact_path()
    if not artifact_path.exists():
        return None
    with artifact_path.open("rb") as handle:
        bundle = pickle.load(handle)
    if not isinstance(bundle, PlayerFormIndexModelBundle):
        return None
    return bundle


def default_player_form_index_artifact_path() -> Path:
    settings = get_settings()
    return settings.resolved_model_artifacts_dir / "player_form_index_model.pkl"


def build_player_baseline_map(events: list[PlayerFormEvent]) -> dict[int, PlayerBaseline]:
    per_player_match: dict[int, dict[int, dict[str, float]]] = defaultdict(dict)
    for event in events:
        if event.player_id is None:
            continue
        match_bucket = per_player_match[event.player_id].setdefault(
            event.match_id,
            {"shots": 0.0, "xg": 0.0, "progressive_actions": 0.0, "pressures": 0.0, "cards": 0.0},
        )
        match_bucket["shots"] += 1.0 if has_shot(event.event_data) else 0.0
        match_bucket["xg"] += event_xg(event.event_data)
        match_bucket["progressive_actions"] += 1.0 if is_progressive_event(event) else 0.0
        match_bucket["pressures"] += 1.0 if event.under_pressure else 0.0
        match_bucket["cards"] += event_card_weight(event.event_data)

    baselines: dict[int, PlayerBaseline] = {}
    for player_id, matches in per_player_match.items():
        sample = float(len(matches))
        if sample <= 0:
            continue
        totals = {"shots": 0.0, "xg": 0.0, "progressive_actions": 0.0, "pressures": 0.0, "cards": 0.0}
        for bucket in matches.values():
            for key in totals:
                totals[key] += bucket[key]
        baselines[player_id] = PlayerBaseline(
            local_player_id=player_id,
            local_player_name=None,
            match_sample=int(sample),
            avg_shots=round(totals["shots"] / sample, 2),
            avg_xg=round(totals["xg"] / sample, 3),
            avg_progressive_actions=round(totals["progressive_actions"] / sample, 2),
            avg_pressures=round(totals["pressures"] / sample, 2),
            avg_cards=round(totals["cards"] / sample, 2),
            note="Baseline derivado do conjunto histórico para treino do player_form_index.",
        )
    return baselines


def teacher_player_form_score(features: dict[str, float], *, has_focus_player: bool) -> tuple[float, float]:
    score = safe_bounded_score(48 + features["xg_gap"] * 22 + features["recent_focus_count"] * 4)
    confidence = features["completeness"] * (0.62 if has_focus_player else 0.38)
    confidence = max(0.05, min(confidence, 1.0))
    return round(score, 1), round(confidence, 2)


def compute_future_form_score(
    *,
    future_player_window: list[PlayerFormEvent],
    future_team_window: list[PlayerFormEvent],
    player_baseline: PlayerBaseline,
) -> float:
    future_progressive = float(sum(is_progressive_event(item) for item in future_player_window))
    future_shots = float(sum(has_shot(item.event_data) for item in future_player_window))
    future_xg = float(sum(event_xg(item.event_data) for item in future_player_window))
    future_involvement_share = safe_share(float(len(future_player_window)), float(len(future_team_window)))
    baseline_penalty = (
        safe_number(player_baseline.avg_progressive_actions) * 1.2
        + safe_number(player_baseline.avg_cards) * 6.0
    )
    raw_score = (
        50.0
        + future_progressive * 6.0
        + future_shots * 8.0
        + future_xg * 35.0
        + future_involvement_share * 25.0
        - baseline_penalty
    )
    return round(safe_bounded_score(raw_score), 1)


def infer_score_diff(match_events: list[PlayerFormEvent], team_id: int, current_second: int) -> int:
    team_goals = 0
    opponent_goals = 0
    for event in match_events:
        if event.clock_seconds > current_second:
            break
        if not is_goal(event.event_data):
            continue
        if event.team_id == team_id:
            team_goals += 1
        else:
            opponent_goals += 1
    return team_goals - opponent_goals


def is_progressive_event(event: PlayerFormEvent) -> bool:
    return is_progressive_action(
        event.location_x,
        event.location_y,
        event.event_data or {},
    )


def has_shot(event_data: dict[str, Any] | None) -> bool:
    return isinstance((event_data or {}).get("shot"), dict)


def event_xg(event_data: dict[str, Any] | None) -> float:
    shot = (event_data or {}).get("shot")
    if not isinstance(shot, dict):
        return 0.0
    return coerce_stat(shot.get("statsbomb_xg"))


def is_goal(event_data: dict[str, Any] | None) -> bool:
    shot = (event_data or {}).get("shot")
    if not isinstance(shot, dict):
        return False
    outcome_name = str((shot.get("outcome") or {}).get("name") or "").lower()
    return "goal" in outcome_name


def is_on_target_shot(event_data: dict[str, Any] | None) -> bool:
    shot = (event_data or {}).get("shot")
    if not isinstance(shot, dict):
        return False
    outcome_name = str((shot.get("outcome") or {}).get("name") or "").lower()
    return any(token in outcome_name for token in ("goal", "saved", "saved to post"))


def is_off_target_shot(event_data: dict[str, Any] | None) -> bool:
    shot = (event_data or {}).get("shot")
    if not isinstance(shot, dict):
        return False
    outcome_name = str((shot.get("outcome") or {}).get("name") or "").lower()
    return any(token in outcome_name for token in ("off t", "wayward", "post", "bar"))


def is_box_entry(event: PlayerFormEvent) -> bool:
    payload = event.event_data or {}
    for key in ("pass", "carry"):
        item = payload.get(key)
        if not isinstance(item, dict):
            continue
        end_location = item.get("end_location")
        if not isinstance(end_location, list) or len(end_location) < 2:
            continue
        end_x = coerce_stat(end_location[0])
        end_y = coerce_stat(end_location[1])
        if end_x >= 102 and 18 <= end_y <= 62:
            return True
    return False


def event_card_weight(event_data: dict[str, Any] | None) -> float:
    payload = event_data or {}
    for key in ("bad_behaviour", "foul_committed"):
        item = payload.get(key)
        if not isinstance(item, dict):
            continue
        card_name = str((item.get("card") or {}).get("name") or "").lower()
        if "red" in card_name:
            return 1.0
        if "yellow" in card_name:
            return 0.5
    return 0.0


def mean_absolute_error(y_true: list[float], y_pred: list[float]) -> float:
    return sum(abs(left - right) for left, right in zip(y_true, y_pred, strict=False)) / max(1, len(y_true))


def root_mean_squared_error(y_true: list[float], y_pred: list[float]) -> float:
    return math.sqrt(
        sum((left - right) ** 2 for left, right in zip(y_true, y_pred, strict=False)) / max(1, len(y_true))
    )


def safe_number(value: Any) -> float:
    try:
        if value is None or value == "":
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def safe_share(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def safe_bounded_score(value: float) -> float:
    return max(0.0, min(100.0, value))
