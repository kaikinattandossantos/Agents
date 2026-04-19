from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import datetime as dt
from functools import lru_cache
import json
from pathlib import Path
import pickle
from typing import Any

from app.core.config import get_settings
from app.ml.model_card_booster import (
    CardModelEvent,
    build_card_model_events_from_session,
    compute_dangerous_proxy,
    event_red_card,
    event_xg,
    has_shot,
    infer_live_score,
    is_box_entry,
    is_corner,
    is_goalkeeper_save,
    is_off_target_shot,
    is_on_target_shot,
    is_progressive_event,
    safe_bounded_score,
    safe_number,
    safe_share,
)


COMMON_HORIZON_CARD_FEATURE_ORDER = [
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
    "momentum_delta",
]

HORIZON_CARD_FEATURE_ORDERS: dict[str, list[str]] = {
    "card_risk_model": [
        *COMMON_HORIZON_CARD_FEATURE_ORDER,
        "focus_fouls",
        "focus_yellow_cards",
        "focus_red_cards",
        "focus_card_load",
        "opponent_card_load",
    ],
    "next_dangerous_event_model": [
        *COMMON_HORIZON_CARD_FEATURE_ORDER,
        "recent_box_entries",
        "recent_progressive_actions",
        "recent_shots",
        "recent_corners",
    ],
}

DEFAULT_LABEL_HORIZONS = {
    "card_risk_model": 10 * 60,
    "next_dangerous_event_model": 3 * 60,
}


@dataclass(slots=True)
class HorizonCardSnapshotRow:
    model_name: str
    match_id: int
    match_date: dt.date | None
    team_id: int
    snapshot_second: int
    features: dict[str, float]
    label: int

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model_name": self.model_name,
            "match_id": self.match_id,
            "match_date": self.match_date.isoformat() if isinstance(self.match_date, dt.date) else None,
            "team_id": self.team_id,
            "snapshot_second": self.snapshot_second,
            "label": self.label,
        }
        payload.update({name: round(float(value), 4) for name, value in self.features.items()})
        return payload

    def feature_dict(self) -> dict[str, float]:
        return {name: float(self.features.get(name, 0.0)) for name in HORIZON_CARD_FEATURE_ORDERS[self.model_name]}


@dataclass(slots=True)
class HorizonCardModelBundle:
    model: Any
    feature_order: list[str]
    model_name: str
    model_version: str
    trained_at: str
    metrics: dict[str, float]


@dataclass(slots=True)
class HorizonCardPrediction:
    score: float
    confidence: float
    probability: float
    signals: list[str]
    source: str = "ml"


def build_live_horizon_card_features(model_name: str, state: dict[str, Any]) -> dict[str, float]:
    feature_order = HORIZON_CARD_FEATURE_ORDERS.get(model_name)
    if not feature_order:
        raise ValueError(f"Modelo nao suportado para horizon classifier: {model_name}")
    focus_stats = state.get("focus_stats") or {}
    opponent_stats = state.get("opponent_stats") or {}
    focus_attack_intensity = safe_number(state.get("focus_attack_intensity"))
    opponent_attack_intensity = safe_number(state.get("opponent_attack_intensity"))
    focus_red = safe_number(focus_stats.get("redcards"))
    opponent_red = safe_number(opponent_stats.get("redcards"))
    focus_yellow = safe_number(focus_stats.get("yellowcards"))
    opponent_yellow = safe_number(opponent_stats.get("yellowcards"))
    focus_dangerous = safe_number(focus_stats.get("dangerous_attacks"))
    opponent_dangerous = safe_number(opponent_stats.get("dangerous_attacks"))
    focus_on_target = safe_number(focus_stats.get("on_target"))
    opponent_on_target = safe_number(opponent_stats.get("on_target"))
    focus_possession = safe_number(focus_stats.get("possession_rt"))
    minute = safe_number(state.get("minute"))
    base_features = {
        "minute": minute,
        "score_diff": safe_number(state.get("score_diff")),
        "focus_live_goals": safe_number(state.get("focus_score")),
        "opponent_live_goals": safe_number(state.get("opponent_score")),
        "xg_gap": safe_number(state.get("focus_live_xg_proxy")) - safe_number(state.get("opponent_live_xg_proxy")),
        "focus_on_target": focus_on_target,
        "focus_off_target": safe_number(focus_stats.get("off_target")),
        "focus_corners": safe_number(focus_stats.get("corners")),
        "focus_dangerous_attacks": focus_dangerous,
        "opponent_on_target": opponent_on_target,
        "opponent_dangerous_attacks": opponent_dangerous,
        "focus_possession": focus_possession,
        "attack_share": safe_share(focus_attack_intensity, focus_attack_intensity + opponent_attack_intensity),
        "focus_saves": safe_number(focus_stats.get("saves")),
        "red_card_diff": opponent_red - focus_red,
        "time_pressure": safe_share(minute, 90.0),
        "completeness": safe_number(state.get("completeness")),
        "momentum_delta": safe_number(state.get("momentum_delta")),
        "focus_fouls": safe_number(focus_stats.get("fouls")),
        "focus_yellow_cards": focus_yellow,
        "focus_red_cards": focus_red,
        "focus_card_load": focus_yellow + focus_red * 2.5,
        "opponent_card_load": opponent_yellow + opponent_red * 2.5,
        "recent_box_entries": max(0.0, round(focus_dangerous * 0.12, 4)),
        "recent_progressive_actions": max(0.0, round(focus_dangerous * 0.18, 4)),
        "recent_shots": focus_on_target + safe_number(focus_stats.get("off_target")),
        "recent_corners": safe_number(focus_stats.get("corners")),
    }
    return {name: float(base_features.get(name, 0.0)) for name in feature_order}


def build_horizon_card_events_from_session(
    session,
    *,
    limit_matches: int | None = None,
) -> list[CardModelEvent]:
    return build_card_model_events_from_session(session, limit_matches=limit_matches)


def build_horizon_card_training_rows(
    model_name: str,
    events: list[CardModelEvent],
    *,
    sample_every_n_events: int = 12,
    lookback_seconds: int = 600,
    label_horizon_seconds: int | None = None,
) -> list[HorizonCardSnapshotRow]:
    feature_order = HORIZON_CARD_FEATURE_ORDERS.get(model_name)
    if not feature_order:
        raise ValueError(f"Modelo nao suportado para horizon classifier: {model_name}")
    if not events:
        return []

    effective_horizon = label_horizon_seconds or DEFAULT_LABEL_HORIZONS[model_name]
    by_match: dict[int, list[CardModelEvent]] = defaultdict(list)
    for event in sorted(events, key=lambda item: (item.match_id, item.clock_seconds, item.event_index or 0)):
        by_match[event.match_id].append(event)

    rows: list[HorizonCardSnapshotRow] = []
    for match_events in by_match.values():
        if not match_events:
            continue
        home_team_id = int(match_events[0].home_team_id)
        away_team_id = int(match_events[0].away_team_id)
        for index, event in enumerate(match_events):
            if sample_every_n_events > 1 and index % sample_every_n_events != 0:
                continue
            current_second = event.clock_seconds
            current_index = event.event_index or 0
            for team_id in (home_team_id, away_team_id):
                historical_events = [
                    item
                    for item in match_events
                    if is_past_or_current_event(item, current_second=current_second, current_index=current_index)
                ]
                team_history = [item for item in historical_events if item.team_id == team_id]
                opponent_history = [
                    item for item in historical_events if item.team_id is not None and item.team_id != team_id
                ]
                team_window = [
                    item for item in team_history if 0 <= current_second - item.clock_seconds <= lookback_seconds
                ]
                opponent_window = [
                    item for item in opponent_history if 0 <= current_second - item.clock_seconds <= lookback_seconds
                ]
                if not team_window and not opponent_window:
                    continue
                features = build_historical_horizon_features(
                    model_name,
                    match_events=match_events,
                    team_id=team_id,
                    current_second=current_second,
                    team_window=team_window,
                    opponent_window=opponent_window,
                    team_history=team_history,
                    opponent_history=opponent_history,
                )
                label = label_for_model(
                    model_name,
                    match_events=match_events,
                    team_id=team_id,
                    current_second=current_second,
                    current_index=current_index,
                    horizon_seconds=effective_horizon,
                )
                rows.append(
                    HorizonCardSnapshotRow(
                        model_name=model_name,
                        match_id=event.match_id,
                        match_date=event.match_date,
                        team_id=team_id,
                        snapshot_second=current_second,
                        features={name: float(features.get(name, 0.0)) for name in feature_order},
                        label=label,
                    )
                )
    return rows


def train_horizon_card_model(
    model_name: str,
    rows: list[HorizonCardSnapshotRow],
    *,
    output_path: Path | None = None,
) -> dict[str, Any]:
    feature_order = HORIZON_CARD_FEATURE_ORDERS.get(model_name)
    if not feature_order:
        raise ValueError(f"Modelo nao suportado para horizon classifier: {model_name}")
    if len(rows) < 30:
        raise ValueError(f"Sao necessarios ao menos 30 snapshots para treinar {model_name}.")
    try:
        from sklearn.ensemble import HistGradientBoostingClassifier
    except ImportError as exc:
        raise RuntimeError("scikit-learn nao esta instalado. Rode `pip install -e .`.") from exc

    ordered_rows = sorted(
        rows,
        key=lambda item: (item.match_date or dt.date.min, item.match_id, item.snapshot_second, item.team_id),
    )
    split_index = max(1, int(len(ordered_rows) * 0.8))
    if split_index >= len(ordered_rows):
        split_index = len(ordered_rows) - 1
    train_rows = ordered_rows[:split_index]
    valid_rows = ordered_rows[split_index:]

    train_y = [int(row.label) for row in train_rows]
    if len(set(train_y)) < 2:
        raise ValueError(f"O treino do {model_name} precisa de pelo menos 2 classes.")

    train_x = [[row.feature_dict()[name] for name in feature_order] for row in train_rows]
    valid_x = [[row.feature_dict()[name] for name in feature_order] for row in valid_rows]
    valid_y = [int(row.label) for row in valid_rows]

    model = HistGradientBoostingClassifier(
        max_depth=6,
        learning_rate=0.06,
        max_iter=250,
        random_state=42,
    )
    model.fit(train_x, train_y)
    predicted_classes = [int(value) for value in model.predict(valid_x)]
    class_labels = infer_class_labels(model, 2)
    probabilities = [[float(value) for value in row] for row in model.predict_proba(valid_x)]
    positive_probabilities = [
        probability_row[class_labels.index(1)] if 1 in class_labels else 0.0
        for probability_row in probabilities
    ]

    metrics = {
        "accuracy": round(accuracy_score(valid_y, predicted_classes), 4),
        "brier": round(brier_score(valid_y, positive_probabilities), 4),
        "positive_rate": round(sum(valid_y) / max(1, len(valid_y)), 4),
        "row_count": float(len(rows)),
        "validation_rows": float(len(valid_rows)),
    }

    bundle = HorizonCardModelBundle(
        model=model,
        feature_order=list(feature_order),
        model_name=model_name,
        model_version=f"{model_name}_hgbc_v1",
        trained_at=dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        metrics=metrics,
    )
    artifact_path = output_path or default_horizon_card_model_artifact_path(model_name)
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


def score_live_horizon_card_model_with_bundle(
    model_name: str,
    state: dict[str, Any],
    bundle: HorizonCardModelBundle,
) -> HorizonCardPrediction:
    features = build_live_horizon_card_features(model_name, state)
    row = [features.get(name, 0.0) for name in bundle.feature_order]
    probabilities = [float(value) for value in bundle.model.predict_proba([row])[0]]
    class_labels = infer_class_labels(bundle.model, len(probabilities))
    probability_map = {label: probabilities[index] for index, label in enumerate(class_labels)}
    positive_probability = probability_map.get(1, 0.0)
    completeness = safe_number(state.get("completeness"))
    confidence = max(0.25, min(0.98, completeness * 0.45 + abs(positive_probability - 0.5) * 1.1))
    return HorizonCardPrediction(
        score=round(safe_bounded_score(positive_probability * 100.0), 1),
        confidence=round(confidence, 2),
        probability=round(positive_probability, 4),
        signals=[
            f"modelo treinado: {bundle.model_version}",
            f"probabilidade positiva: {positive_probability:.2f}",
            f"brier de validação: {bundle.metrics.get('brier', 0.0):.2f}",
        ],
    )


@lru_cache(maxsize=8)
def load_horizon_card_model_bundle(
    model_name: str,
    path: str | None = None,
) -> HorizonCardModelBundle | None:
    artifact_path = Path(path) if path else default_horizon_card_model_artifact_path(model_name)
    if not artifact_path.exists():
        return None
    with artifact_path.open("rb") as handle:
        bundle = pickle.load(handle)
    if not isinstance(bundle, HorizonCardModelBundle):
        return None
    if bundle.model_name != model_name:
        return None
    return bundle


def default_horizon_card_model_artifact_path(model_name: str) -> Path:
    settings = get_settings()
    return settings.resolved_model_artifacts_dir / f"{model_name}_model.pkl"


def build_historical_horizon_features(
    model_name: str,
    *,
    match_events: list[CardModelEvent],
    team_id: int,
    current_second: int,
    team_window: list[CardModelEvent],
    opponent_window: list[CardModelEvent],
    team_history: list[CardModelEvent],
    opponent_history: list[CardModelEvent],
) -> dict[str, float]:
    focus_goals, opponent_goals = infer_live_score(match_events, team_id, current_second)
    focus_dangerous = compute_dangerous_proxy(team_window)
    opponent_dangerous = compute_dangerous_proxy(opponent_window)
    focus_on_target = float(sum(is_on_target_shot(item.event_data) for item in team_window))
    opponent_on_target = float(sum(is_on_target_shot(item.event_data) for item in opponent_window))
    focus_possession = safe_share(float(len(team_window)), float(len(team_window) + len(opponent_window))) * 100.0
    focus_red_cards = float(sum(event_red_card(item.event_data) for item in team_history))
    opponent_red_cards = float(sum(event_red_card(item.event_data) for item in opponent_history))
    focus_yellow_cards = float(sum(event_yellow_card(item.event_data) for item in team_history))
    opponent_yellow_cards = float(sum(event_yellow_card(item.event_data) for item in opponent_history))
    focus_fouls = float(sum(event_foul_committed(item.event_data) for item in team_history))
    xg_gap = sum(event_xg(item.event_data) for item in team_window) - sum(
        event_xg(item.event_data) for item in opponent_window
    )
    momentum_delta = (
        (focus_dangerous - opponent_dangerous) * 2.5
        + (focus_possession - 50.0) * 0.3
        + (focus_on_target - opponent_on_target) * 4.0
    )
    base_features = {
        "minute": round(current_second / 60.0, 4),
        "score_diff": float(focus_goals - opponent_goals),
        "focus_live_goals": float(focus_goals),
        "opponent_live_goals": float(opponent_goals),
        "xg_gap": round(xg_gap, 4),
        "focus_on_target": focus_on_target,
        "focus_off_target": float(sum(is_off_target_shot(item.event_data) for item in team_window)),
        "focus_corners": float(sum(is_corner(item.event_data) for item in team_window)),
        "focus_dangerous_attacks": round(focus_dangerous, 4),
        "opponent_on_target": opponent_on_target,
        "opponent_dangerous_attacks": round(opponent_dangerous, 4),
        "focus_possession": round(focus_possession, 4),
        "attack_share": round(safe_share(focus_dangerous, focus_dangerous + opponent_dangerous), 4),
        "focus_saves": float(sum(is_goalkeeper_save(item.event_data) for item in team_window)),
        "red_card_diff": float(opponent_red_cards - focus_red_cards),
        "time_pressure": round(safe_share(current_second / 60.0, 90.0), 4),
        "completeness": 0.9,
        "momentum_delta": round(momentum_delta, 4),
        "focus_fouls": focus_fouls,
        "focus_yellow_cards": focus_yellow_cards,
        "focus_red_cards": focus_red_cards,
        "focus_card_load": focus_yellow_cards + focus_red_cards * 2.5,
        "opponent_card_load": opponent_yellow_cards + opponent_red_cards * 2.5,
        "recent_box_entries": float(sum(is_box_entry(item) for item in team_window)),
        "recent_progressive_actions": float(sum(is_progressive_event(item) for item in team_window)),
        "recent_shots": float(sum(has_shot(item.event_data) for item in team_window)),
        "recent_corners": float(sum(is_corner(item.event_data) for item in team_window)),
    }
    return {name: float(base_features.get(name, 0.0)) for name in HORIZON_CARD_FEATURE_ORDERS[model_name]}


def label_for_model(
    model_name: str,
    *,
    match_events: list[CardModelEvent],
    team_id: int,
    current_second: int,
    current_index: int,
    horizon_seconds: int,
) -> int:
    upper_bound = current_second + max(1, horizon_seconds)
    future_events = [
        item
        for item in match_events
        if item.team_id == team_id and is_future_event(item, current_second=current_second, current_index=current_index)
        and item.clock_seconds <= upper_bound
    ]
    if model_name == "card_risk_model":
        return int(any(is_card_event(item.event_data) for item in future_events))
    if model_name == "next_dangerous_event_model":
        return int(any(is_dangerous_future_event(item) for item in future_events))
    raise ValueError(f"Modelo nao suportado para rotulo: {model_name}")


def is_past_or_current_event(event: CardModelEvent, *, current_second: int, current_index: int) -> bool:
    event_index = event.event_index or 0
    return event.clock_seconds < current_second or (event.clock_seconds == current_second and event_index <= current_index)


def is_future_event(event: CardModelEvent, *, current_second: int, current_index: int) -> bool:
    event_index = event.event_index or 0
    return event.clock_seconds > current_second or (event.clock_seconds == current_second and event_index > current_index)


def event_yellow_card(event_data: dict[str, Any] | None) -> int:
    payload = event_data or {}
    for key in ("bad_behaviour", "foul_committed"):
        item = payload.get(key)
        if not isinstance(item, dict):
            continue
        card_name = str((item.get("card") or {}).get("name") or "").lower()
        if "yellow" in card_name:
            return 1
    return 0


def event_foul_committed(event_data: dict[str, Any] | None) -> int:
    payload = event_data or {}
    return 1 if isinstance(payload.get("foul_committed"), dict) else 0


def is_card_event(event_data: dict[str, Any] | None) -> bool:
    return bool(event_yellow_card(event_data) or event_red_card(event_data))


def is_dangerous_future_event(event: CardModelEvent) -> bool:
    return bool(has_shot(event.event_data) or is_corner(event.event_data) or is_box_entry(event))


def infer_class_labels(model: Any, probability_count: int) -> list[int]:
    raw_classes = getattr(model, "classes_", None)
    if raw_classes is None:
        return list(range(probability_count))
    return [int(value) for value in raw_classes]


def accuracy_score(y_true: list[int], y_pred: list[int]) -> float:
    if not y_true:
        return 0.0
    correct = sum(1 for left, right in zip(y_true, y_pred, strict=False) if left == right)
    return correct / len(y_true)


def brier_score(y_true: list[int], y_prob: list[float]) -> float:
    if not y_true:
        return 0.0
    return sum((float(left) - right) ** 2 for left, right in zip(y_true, y_prob, strict=False)) / len(y_true)
