from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
import datetime as dt
from functools import lru_cache
import json
from pathlib import Path
import pickle
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Event, Match
from app.repositories.live import coerce_stat, is_progressive_action


BOOSTER_MODEL_NAMES = [
    "player_baseline_engine",
    "next_action_predictor",
    "next_zone_predictor",
    "possession_value_engine",
    "chance_creation_model",
    "shot_outcome_model",
    "finishing_oe_model",
    "goalkeeper_shotstop_model",
]

LIVE_CARD_FEATURE_ORDER = [
    "minute",
    "score_diff",
    "focus_live_goals",
    "opponent_live_goals",
    "xg_gap",
    "focus_on_target",
    "focus_off_target",
    "focus_corners",
    "focus_dangerous_attacks",
    "opponent_on_target",
    "opponent_dangerous_attacks",
    "focus_possession",
    "attack_share",
    "focus_saves",
    "red_card_diff",
    "time_pressure",
    "completeness",
]


@dataclass(slots=True)
class CardModelEvent:
    match_id: int
    match_date: dt.date | None
    home_team_id: int
    away_team_id: int
    minute: int
    second: int
    team_id: int | None
    event_index: int | None
    event_data: dict[str, Any] | None
    location_x: float | None = None
    location_y: float | None = None
    possession: int | None = None
    possession_team_id: int | None = None
    under_pressure: bool | None = None
    counterpress: bool | None = None

    @property
    def clock_seconds(self) -> int:
        return max(0, self.minute) * 60 + max(0, self.second)


@dataclass(slots=True)
class CardModelSnapshotRow:
    model_name: str
    match_id: int
    match_date: dt.date | None
    team_id: int
    snapshot_second: int
    minute: float
    score_diff: float
    focus_live_goals: float
    opponent_live_goals: float
    xg_gap: float
    focus_on_target: float
    focus_off_target: float
    focus_corners: float
    focus_dangerous_attacks: float
    opponent_on_target: float
    opponent_dangerous_attacks: float
    focus_possession: float
    attack_share: float
    focus_saves: float
    red_card_diff: float
    time_pressure: float
    completeness: float
    teacher_score: float

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if isinstance(self.match_date, dt.date):
            payload["match_date"] = self.match_date.isoformat()
        return payload

    def feature_dict(self) -> dict[str, float]:
        return {name: float(getattr(self, name)) for name in LIVE_CARD_FEATURE_ORDER}


@dataclass(slots=True)
class CardModelBundle:
    model: Any
    feature_order: list[str]
    model_name: str
    model_version: str
    trained_at: str
    metrics: dict[str, float]


@dataclass(slots=True)
class CardModelPrediction:
    score: float
    confidence: float
    signals: list[str]
    source: str = "ml"


def build_live_card_features(state: dict[str, Any]) -> dict[str, float]:
    focus_stats = state.get("focus_stats") or {}
    opponent_stats = state.get("opponent_stats") or {}
    focus_attack_intensity = safe_number(state.get("focus_attack_intensity"))
    opponent_attack_intensity = safe_number(state.get("opponent_attack_intensity"))
    focus_red = safe_number(focus_stats.get("redcards"))
    opponent_red = safe_number(opponent_stats.get("redcards"))
    focus_possession = safe_number(focus_stats.get("possession_rt"))
    minute = safe_number(state.get("minute"))
    return {
        "minute": minute,
        "score_diff": safe_number(state.get("score_diff")),
        "focus_live_goals": safe_number(state.get("focus_score")),
        "opponent_live_goals": safe_number(state.get("opponent_score")),
        "xg_gap": safe_number(state.get("focus_live_xg_proxy")) - safe_number(state.get("opponent_live_xg_proxy")),
        "focus_on_target": safe_number(focus_stats.get("on_target")),
        "focus_off_target": safe_number(focus_stats.get("off_target")),
        "focus_corners": safe_number(focus_stats.get("corners")),
        "focus_dangerous_attacks": safe_number(focus_stats.get("dangerous_attacks")),
        "opponent_on_target": safe_number(opponent_stats.get("on_target")),
        "opponent_dangerous_attacks": safe_number(opponent_stats.get("dangerous_attacks")),
        "focus_possession": focus_possession,
        "attack_share": safe_share(focus_attack_intensity, focus_attack_intensity + opponent_attack_intensity),
        "focus_saves": safe_number(focus_stats.get("saves")),
        "red_card_diff": opponent_red - focus_red,
        "time_pressure": safe_share(minute, 90.0),
        "completeness": safe_number(state.get("completeness")),
    }


def teacher_score_for_model(model_name: str, features: dict[str, float]) -> float:
    if model_name == "player_baseline_engine":
        raw = 45 + features["attack_share"] * 18 + features["focus_on_target"] * 2 - features["red_card_diff"] * 1.5
    elif model_name == "next_action_predictor":
        raw = 42 + features["attack_share"] * 42 + features["focus_possession"] * 0.18
    elif model_name == "next_zone_predictor":
        raw = 38 + features["focus_dangerous_attacks"] * 0.55 + features["focus_possession"] * 0.2
    elif model_name == "possession_value_engine":
        live_xg_proxy = max(0.0, features["xg_gap"] + 0.5)
        raw = 35 + live_xg_proxy * 28 + features["focus_dangerous_attacks"] * 0.35
    elif model_name == "chance_creation_model":
        raw = 30 + features["focus_corners"] * 4 + features["focus_dangerous_attacks"] * 0.45 + features["focus_on_target"] * 8
    elif model_name == "shot_outcome_model":
        live_xg_proxy = max(0.0, features["xg_gap"] + 0.5)
        raw = 28 + live_xg_proxy * 30 + features["focus_on_target"] * 7
    elif model_name == "finishing_oe_model":
        goals_minus_proxy = features["focus_live_goals"] - max(0.0, features["xg_gap"] + 0.5)
        raw = 50 + goals_minus_proxy * 18
    elif model_name == "goalkeeper_shotstop_model":
        saves_delta = features["focus_saves"] - max(0.0, features["opponent_on_target"] - features["opponent_live_goals"])
        raw = 52 + saves_delta * 12
    else:
        raw = 50.0
    return round(safe_bounded_score(raw), 1)


def build_card_model_events_from_session(
    session: Session,
    *,
    limit_matches: int | None = None,
) -> list[CardModelEvent]:
    match_ids: list[int] | None = None
    if limit_matches:
        match_rows = session.execute(
            select(Match.id).order_by(Match.match_date.desc().nullslast(), Match.id.desc()).limit(limit_matches)
        ).all()
        match_ids = [row[0] for row in match_rows]
        if not match_ids:
            return []
    query = (
        select(
            Event.match_id,
            Match.match_date,
            Match.home_team_id,
            Match.away_team_id,
            Event.minute,
            Event.second,
            Event.team_id,
            Event.index,
            Event.event_data,
            Event.location_x,
            Event.location_y,
            Event.possession,
            Event.possession_team_id,
            Event.under_pressure,
            Event.counterpress,
        )
        .join(Match, Match.id == Event.match_id)
        .where(
            Event.minute.is_not(None),
            Match.home_team_id.is_not(None),
            Match.away_team_id.is_not(None),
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
    events: list[CardModelEvent] = []
    for row in rows:
        events.append(
            CardModelEvent(
                match_id=row[0],
                match_date=row[1],
                home_team_id=int(row[2]),
                away_team_id=int(row[3]),
                minute=int(row[4] or 0),
                second=int(row[5] or 0),
                team_id=int(row[6]) if row[6] is not None else None,
                event_index=row[7],
                event_data=row[8] if isinstance(row[8], dict) else None,
                location_x=coerce_stat(row[9]) if row[9] is not None else None,
                location_y=coerce_stat(row[10]) if row[10] is not None else None,
                possession=int(row[11]) if row[11] is not None else None,
                possession_team_id=int(row[12]) if row[12] is not None else None,
                under_pressure=bool(row[13]) if row[13] is not None else None,
                counterpress=bool(row[14]) if row[14] is not None else None,
            )
        )
    return events


def build_card_model_training_rows(
    model_name: str,
    events: list[CardModelEvent],
    *,
    sample_every_n_events: int = 12,
    lookback_seconds: int = 600,
) -> list[CardModelSnapshotRow]:
    if not events:
        return []
    by_match: dict[int, list[CardModelEvent]] = defaultdict(list)
    for event in sorted(events, key=lambda item: (item.match_id, item.clock_seconds, item.event_index or 0)):
        by_match[event.match_id].append(event)
    rows: list[CardModelSnapshotRow] = []
    for match_events in by_match.values():
        if not match_events:
            continue
        home_team_id = int(match_events[0].home_team_id)
        away_team_id = int(match_events[0].away_team_id)
        for index, event in enumerate(match_events):
            if sample_every_n_events > 1 and index % sample_every_n_events != 0:
                continue
            current_second = event.clock_seconds
            for team_id in (home_team_id, away_team_id):
                team_window = [
                    item for item in match_events if item.team_id == team_id and 0 <= current_second - item.clock_seconds <= lookback_seconds
                ]
                opponent_window = [
                    item
                    for item in match_events
                    if item.team_id is not None and item.team_id != team_id and 0 <= current_second - item.clock_seconds <= lookback_seconds
                ]
                if not team_window and not opponent_window:
                    continue
                focus_goals, opponent_goals = infer_live_score(match_events, team_id, current_second)
                focus_on_target = float(sum(is_on_target_shot(item.event_data) for item in team_window))
                focus_off_target = float(sum(is_off_target_shot(item.event_data) for item in team_window))
                focus_corners = float(sum(is_corner(item.event_data) for item in team_window))
                focus_dangerous = compute_dangerous_proxy(team_window)
                opponent_dangerous = compute_dangerous_proxy(opponent_window)
                opponent_on_target = float(sum(is_on_target_shot(item.event_data) for item in opponent_window))
                focus_saves = float(sum(is_goalkeeper_save(item.event_data) for item in team_window))
                focus_xg = sum(event_xg(item.event_data) for item in team_window)
                opponent_xg = sum(event_xg(item.event_data) for item in opponent_window)
                focus_red = float(sum(event_red_card(item.event_data) for item in team_window))
                opponent_red = float(sum(event_red_card(item.event_data) for item in opponent_window))
                total_events = float(len(team_window) + len(opponent_window))
                features = {
                    "minute": float(event.minute),
                    "score_diff": float(focus_goals - opponent_goals),
                    "focus_live_goals": float(focus_goals),
                    "opponent_live_goals": float(opponent_goals),
                    "xg_gap": round(focus_xg - opponent_xg, 4),
                    "focus_on_target": focus_on_target,
                    "focus_off_target": focus_off_target,
                    "focus_corners": focus_corners,
                    "focus_dangerous_attacks": round(focus_dangerous, 4),
                    "opponent_on_target": opponent_on_target,
                    "opponent_dangerous_attacks": round(opponent_dangerous, 4),
                    "focus_possession": round(safe_share(float(len(team_window)), total_events) * 100.0, 4),
                    "attack_share": round(safe_share(focus_dangerous, focus_dangerous + opponent_dangerous), 4),
                    "focus_saves": focus_saves,
                    "red_card_diff": float(opponent_red - focus_red),
                    "time_pressure": round(safe_share(float(event.minute), 90.0), 4),
                    "completeness": 0.9,
                }
                teacher_score = teacher_score_for_model(model_name, features)
                rows.append(
                    CardModelSnapshotRow(
                        model_name=model_name,
                        match_id=event.match_id,
                        match_date=event.match_date,
                        team_id=team_id,
                        snapshot_second=current_second,
                        minute=features["minute"],
                        score_diff=features["score_diff"],
                        focus_live_goals=features["focus_live_goals"],
                        opponent_live_goals=features["opponent_live_goals"],
                        xg_gap=features["xg_gap"],
                        focus_on_target=features["focus_on_target"],
                        focus_off_target=features["focus_off_target"],
                        focus_corners=features["focus_corners"],
                        focus_dangerous_attacks=features["focus_dangerous_attacks"],
                        opponent_on_target=features["opponent_on_target"],
                        opponent_dangerous_attacks=features["opponent_dangerous_attacks"],
                        focus_possession=features["focus_possession"],
                        attack_share=features["attack_share"],
                        focus_saves=features["focus_saves"],
                        red_card_diff=features["red_card_diff"],
                        time_pressure=features["time_pressure"],
                        completeness=features["completeness"],
                        teacher_score=teacher_score,
                    )
                )
    return rows


def train_card_model(model_name: str, rows: list[CardModelSnapshotRow], *, output_path: Path | None = None) -> dict[str, Any]:
    if model_name not in BOOSTER_MODEL_NAMES:
        raise ValueError(f"Modelo nao suportado para booster: {model_name}")
    if len(rows) < 30:
        raise ValueError(f"Sao necessarios ao menos 30 snapshots para treinar {model_name}.")
    try:
        from sklearn.ensemble import HistGradientBoostingRegressor
    except ImportError as exc:
        raise RuntimeError("scikit-learn nao esta instalado. Rode `pip install -e .`.") from exc
    ordered_rows = sorted(
        rows,
        key=lambda item: (
            item.match_date or dt.date.min,
            item.match_id,
            item.snapshot_second,
            item.team_id,
        ),
    )
    split_index = max(1, int(len(ordered_rows) * 0.8))
    if split_index >= len(ordered_rows):
        split_index = len(ordered_rows) - 1
    train_rows = ordered_rows[:split_index]
    valid_rows = ordered_rows[split_index:]
    train_x = [[row.feature_dict()[name] for name in LIVE_CARD_FEATURE_ORDER] for row in train_rows]
    train_y = [row.teacher_score for row in train_rows]
    valid_x = [[row.feature_dict()[name] for name in LIVE_CARD_FEATURE_ORDER] for row in valid_rows]
    valid_y = [row.teacher_score for row in valid_rows]
    model = HistGradientBoostingRegressor(max_depth=6, learning_rate=0.06, max_iter=250, random_state=42)
    model.fit(train_x, train_y)
    predictions = [float(value) for value in model.predict(valid_x)]
    metrics = {
        "mae_teacher": round(mean_absolute_error(valid_y, predictions), 4),
        "rmse_teacher": round(root_mean_squared_error(valid_y, predictions), 4),
        "row_count": float(len(rows)),
        "validation_rows": float(len(valid_rows)),
    }
    bundle = CardModelBundle(
        model=model,
        feature_order=list(LIVE_CARD_FEATURE_ORDER),
        model_name=model_name,
        model_version=f"{model_name}_hgbr_v1",
        trained_at=dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        metrics=metrics,
    )
    artifact_path = output_path or default_card_model_artifact_path(model_name)
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    with artifact_path.open("wb") as handle:
        pickle.dump(bundle, handle)
    with artifact_path.with_suffix(".metrics.json").open("w", encoding="utf-8") as handle:
        json.dump(
            {
                "model_name": bundle.model_name,
                "feature_order": bundle.feature_order,
                "model_version": bundle.model_version,
                "trained_at": bundle.trained_at,
                "metrics": bundle.metrics,
            },
            handle,
            ensure_ascii=False,
            indent=2,
        )
    return {"artifact_path": str(artifact_path), "metrics": metrics}


def score_live_card_model_with_bundle(
    model_name: str,
    state: dict[str, Any],
    bundle: CardModelBundle,
) -> CardModelPrediction:
    features = build_live_card_features(state)
    row = [features.get(name, 0.0) for name in bundle.feature_order]
    prediction = safe_bounded_score(float(bundle.model.predict([row])[0]))
    completeness = safe_number(state.get("completeness"))
    confidence = max(0.25, min(0.95, completeness * 0.85))
    return CardModelPrediction(
        score=round(prediction, 1),
        confidence=round(confidence, 2),
        signals=[
            f"modelo treinado: {bundle.model_version}",
            f"mae teacher validação: {bundle.metrics.get('mae_teacher', 0.0):.2f}",
            f"xg gap live: {features['xg_gap']:.2f}",
        ],
    )


@lru_cache(maxsize=32)
def load_card_model_bundle(model_name: str, path: str | None = None) -> CardModelBundle | None:
    artifact_path = Path(path) if path else default_card_model_artifact_path(model_name)
    if not artifact_path.exists():
        return None
    with artifact_path.open("rb") as handle:
        bundle = pickle.load(handle)
    if not isinstance(bundle, CardModelBundle):
        return None
    if bundle.model_name != model_name:
        return None
    return bundle


def default_card_model_artifact_path(model_name: str) -> Path:
    settings = get_settings()
    return settings.resolved_model_artifacts_dir / f"{model_name}_model.pkl"


def infer_live_score(match_events: list[CardModelEvent], team_id: int, current_second: int) -> tuple[int, int]:
    focus_goals = 0
    opponent_goals = 0
    for event in match_events:
        if event.clock_seconds > current_second:
            break
        if not is_goal(event.event_data):
            continue
        if event.team_id == team_id:
            focus_goals += 1
        else:
            opponent_goals += 1
    return focus_goals, opponent_goals


def compute_dangerous_proxy(events: list[CardModelEvent]) -> float:
    progressive = float(sum(is_progressive_event(item) for item in events))
    on_target = float(sum(is_on_target_shot(item.event_data) for item in events))
    box_entries = float(sum(is_box_entry(item) for item in events))
    return progressive + on_target * 2.0 + box_entries * 1.5


def is_progressive_event(event: CardModelEvent) -> bool:
    return is_progressive_action(event.location_x, event.location_y, event.event_data or {})


def event_xg(event_data: dict[str, Any] | None) -> float:
    shot = (event_data or {}).get("shot")
    if not isinstance(shot, dict):
        return 0.0
    return coerce_stat(shot.get("statsbomb_xg"))


def has_shot(event_data: dict[str, Any] | None) -> bool:
    return isinstance((event_data or {}).get("shot"), dict)


def is_goal(event_data: dict[str, Any] | None) -> bool:
    shot = (event_data or {}).get("shot")
    if not isinstance(shot, dict):
        return False
    return "goal" in str((shot.get("outcome") or {}).get("name") or "").lower()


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


def is_corner(event_data: dict[str, Any] | None) -> bool:
    payload = event_data or {}
    pass_payload = payload.get("pass")
    if not isinstance(pass_payload, dict):
        return False
    return bool(pass_payload.get("type", {}).get("name", "").lower() == "corner")


def is_goalkeeper_save(event_data: dict[str, Any] | None) -> bool:
    payload = event_data or {}
    gk = payload.get("goalkeeper")
    if not isinstance(gk, dict):
        return False
    outcome = str((gk.get("outcome") or {}).get("name") or "").lower()
    return "saved" in outcome


def is_box_entry(event: CardModelEvent) -> bool:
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


def event_red_card(event_data: dict[str, Any] | None) -> int:
    payload = event_data or {}
    for key in ("bad_behaviour", "foul_committed"):
        item = payload.get(key)
        if not isinstance(item, dict):
            continue
        card_name = str((item.get("card") or {}).get("name") or "").lower()
        if "red" in card_name:
            return 1
    return 0


def mean_absolute_error(y_true: list[float], y_pred: list[float]) -> float:
    return sum(abs(left - right) for left, right in zip(y_true, y_pred, strict=False)) / max(1, len(y_true))


def root_mean_squared_error(y_true: list[float], y_pred: list[float]) -> float:
    square_sum = sum((left - right) ** 2 for left, right in zip(y_true, y_pred, strict=False))
    return (square_sum / max(1, len(y_true))) ** 0.5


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
