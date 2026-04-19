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
from app.repositories.live import coerce_stat, is_progressive_action


LIVE_MATCH_STATE_FEATURE_ORDER = [
    "minute",
    "score_diff",
    "is_home",
    "xg_gap",
    "attack_share",
    "shots_on_target_gap",
    "dangerous_attack_gap",
    "possession_share",
    "red_card_diff",
    "focus_live_goals",
    "opponent_live_goals",
    "time_pressure",
    "completeness",
]


@dataclass(slots=True)
class MatchStateEvent:
    match_id: int
    match_date: dt.date | None
    home_team_id: int
    away_team_id: int
    home_final_score: int
    away_final_score: int
    minute: int
    second: int
    team_id: int | None
    event_index: int | None
    event_data: dict[str, Any] | None
    location_x: float | None = None
    location_y: float | None = None

    @property
    def clock_seconds(self) -> int:
        return max(0, self.minute) * 60 + max(0, self.second)


@dataclass(slots=True)
class MatchStateSnapshotRow:
    match_id: int
    match_date: dt.date | None
    team_id: int
    snapshot_second: int
    minute: float
    score_diff: float
    is_home: float
    xg_gap: float
    attack_share: float
    shots_on_target_gap: float
    dangerous_attack_gap: float
    possession_share: float
    red_card_diff: float
    focus_live_goals: float
    opponent_live_goals: float
    time_pressure: float
    completeness: float
    teacher_score: float
    teacher_confidence: float
    result_class: int

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if isinstance(self.match_date, dt.date):
            payload["match_date"] = self.match_date.isoformat()
        return payload

    def feature_dict(self) -> dict[str, float]:
        return {name: float(getattr(self, name)) for name in LIVE_MATCH_STATE_FEATURE_ORDER}


@dataclass(slots=True)
class MatchStateAdjusterModelBundle:
    model: Any
    feature_order: list[str]
    model_version: str
    trained_at: str
    metrics: dict[str, float]


@dataclass(slots=True)
class MatchStateAdjusterPrediction:
    score: float
    confidence: float
    signals: list[str]
    win_probability: float
    draw_probability: float
    loss_probability: float
    source: str = "ml"


def build_live_match_state_features(state: dict[str, Any]) -> dict[str, float]:
    focus_stats = state.get("focus_stats") or {}
    opponent_stats = state.get("opponent_stats") or {}
    focus_attack_intensity = safe_number(state.get("focus_attack_intensity"))
    opponent_attack_intensity = safe_number(state.get("opponent_attack_intensity"))
    focus_red = safe_number(focus_stats.get("redcards"))
    opponent_red = safe_number(opponent_stats.get("redcards"))
    focus_possession = safe_number(focus_stats.get("possession_rt"))

    return {
        "minute": safe_number(state.get("minute")),
        "score_diff": safe_number(state.get("score_diff")),
        "is_home": 1.0 if state.get("focus_side") == "home" else 0.0,
        "xg_gap": safe_number(state.get("focus_live_xg_proxy")) - safe_number(state.get("opponent_live_xg_proxy")),
        "attack_share": safe_share(
            focus_attack_intensity,
            focus_attack_intensity + opponent_attack_intensity,
        ),
        "shots_on_target_gap": safe_number(focus_stats.get("on_target")) - safe_number(opponent_stats.get("on_target")),
        "dangerous_attack_gap": safe_number(focus_stats.get("dangerous_attacks")) - safe_number(opponent_stats.get("dangerous_attacks")),
        "possession_share": focus_possession,
        "red_card_diff": opponent_red - focus_red,
        "focus_live_goals": safe_number(state.get("focus_score")),
        "opponent_live_goals": safe_number(state.get("opponent_score")),
        "time_pressure": safe_share(safe_number(state.get("minute")), 90.0),
        "completeness": safe_number(state.get("completeness")),
    }


def build_match_state_events_from_session(
    session: Session,
    *,
    limit_matches: int | None = None,
) -> list[MatchStateEvent]:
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
            Match.home_team_id,
            Match.away_team_id,
            Match.home_score,
            Match.away_score,
            Event.minute,
            Event.second,
            Event.team_id,
            Event.index,
            Event.event_data,
            Event.location_x,
            Event.location_y,
        )
        .join(Match, Match.id == Event.match_id)
        .where(
            Match.home_score.is_not(None),
            Match.away_score.is_not(None),
            Match.home_team_id.is_not(None),
            Match.away_team_id.is_not(None),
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

    events: list[MatchStateEvent] = []
    for row in rows:
        events.append(
            MatchStateEvent(
                match_id=row[0],
                match_date=row[1],
                home_team_id=int(row[2]),
                away_team_id=int(row[3]),
                home_final_score=int(row[4] or 0),
                away_final_score=int(row[5] or 0),
                minute=int(row[6] or 0),
                second=int(row[7] or 0),
                team_id=int(row[8]) if row[8] is not None else None,
                event_index=row[9],
                event_data=row[10] if isinstance(row[10], dict) else None,
                location_x=coerce_stat(row[11]) if row[11] is not None else None,
                location_y=coerce_stat(row[12]) if row[12] is not None else None,
            )
        )
    return events


def build_match_state_training_rows(
    events: list[MatchStateEvent],
    *,
    sample_every_n_events: int = 12,
    lookback_seconds: int = 600,
) -> list[MatchStateSnapshotRow]:
    if not events:
        return []

    by_match: dict[int, list[MatchStateEvent]] = defaultdict(list)
    for event in sorted(events, key=lambda item: (item.match_id, item.clock_seconds, item.event_index or 0)):
        by_match[event.match_id].append(event)

    rows: list[MatchStateSnapshotRow] = []
    for match_events in by_match.values():
        if not match_events:
            continue
        home_team_id = int(match_events[0].home_team_id)
        away_team_id = int(match_events[0].away_team_id)
        home_final_score = int(match_events[0].home_final_score)
        away_final_score = int(match_events[0].away_final_score)

        for index, event in enumerate(match_events):
            if sample_every_n_events > 1 and index % sample_every_n_events != 0:
                continue
            current_second = event.clock_seconds
            minute = float(event.minute)

            for team_id in (home_team_id, away_team_id):
                team_window = [
                    item for item in match_events
                    if item.team_id == team_id and 0 <= current_second - item.clock_seconds <= lookback_seconds
                ]
                opponent_window = [
                    item for item in match_events
                    if item.team_id is not None and item.team_id != team_id and 0 <= current_second - item.clock_seconds <= lookback_seconds
                ]
                total_window_events = len(team_window) + len(opponent_window)
                if total_window_events <= 0:
                    continue

                focus_goals, opponent_goals = infer_live_score(match_events, team_id, current_second)
                focus_xg = sum(event_xg(item.event_data) for item in team_window)
                opponent_xg = sum(event_xg(item.event_data) for item in opponent_window)
                focus_on_target = float(sum(is_on_target_shot(item.event_data) for item in team_window))
                opponent_on_target = float(sum(is_on_target_shot(item.event_data) for item in opponent_window))
                focus_dangerous = compute_dangerous_proxy(team_window)
                opponent_dangerous = compute_dangerous_proxy(opponent_window)
                focus_red = float(sum(event_red_card(item.event_data) for item in team_window))
                opponent_red = float(sum(event_red_card(item.event_data) for item in opponent_window))

                features = {
                    "minute": minute,
                    "score_diff": float(focus_goals - opponent_goals),
                    "is_home": 1.0 if team_id == home_team_id else 0.0,
                    "xg_gap": round(focus_xg - opponent_xg, 4),
                    "attack_share": round(safe_share(focus_dangerous, focus_dangerous + opponent_dangerous), 4),
                    "shots_on_target_gap": float(focus_on_target - opponent_on_target),
                    "dangerous_attack_gap": round(focus_dangerous - opponent_dangerous, 4),
                    "possession_share": round(safe_share(float(len(team_window)), float(total_window_events)) * 100.0, 4),
                    "red_card_diff": float(opponent_red - focus_red),
                    "focus_live_goals": float(focus_goals),
                    "opponent_live_goals": float(opponent_goals),
                    "time_pressure": round(safe_share(minute, 90.0), 4),
                    "completeness": 0.92,
                }
                teacher_score, teacher_confidence = teacher_match_state_score(features)

                rows.append(
                    MatchStateSnapshotRow(
                        match_id=event.match_id,
                        match_date=event.match_date,
                        team_id=team_id,
                        snapshot_second=current_second,
                        minute=features["minute"],
                        score_diff=features["score_diff"],
                        is_home=features["is_home"],
                        xg_gap=features["xg_gap"],
                        attack_share=features["attack_share"],
                        shots_on_target_gap=features["shots_on_target_gap"],
                        dangerous_attack_gap=features["dangerous_attack_gap"],
                        possession_share=features["possession_share"],
                        red_card_diff=features["red_card_diff"],
                        focus_live_goals=features["focus_live_goals"],
                        opponent_live_goals=features["opponent_live_goals"],
                        time_pressure=features["time_pressure"],
                        completeness=features["completeness"],
                        teacher_score=teacher_score,
                        teacher_confidence=teacher_confidence,
                        result_class=result_class_for_team(
                            team_id=team_id,
                            home_team_id=home_team_id,
                            away_team_id=away_team_id,
                            home_final_score=home_final_score,
                            away_final_score=away_final_score,
                        ),
                    )
                )
    return rows


def train_match_state_adjuster_model(
    rows: list[MatchStateSnapshotRow],
    *,
    output_path: Path | None = None,
) -> dict[str, Any]:
    if len(rows) < 30:
        raise ValueError("Sao necessarios ao menos 30 snapshots para treinar o match_state_adjuster.")
    try:
        from sklearn.ensemble import HistGradientBoostingClassifier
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
            item.team_id,
        ),
    )
    split_index = max(1, int(len(ordered_rows) * 0.8))
    if split_index >= len(ordered_rows):
        split_index = len(ordered_rows) - 1
    train_rows = ordered_rows[:split_index]
    valid_rows = ordered_rows[split_index:]

    train_y = [row.result_class for row in train_rows]
    if len(set(train_y)) < 2:
        raise ValueError("O treino do match_state_adjuster precisa de pelo menos 2 classes de resultado.")

    train_x = [[row.feature_dict()[name] for name in LIVE_MATCH_STATE_FEATURE_ORDER] for row in train_rows]
    valid_x = [[row.feature_dict()[name] for name in LIVE_MATCH_STATE_FEATURE_ORDER] for row in valid_rows]
    valid_y = [row.result_class for row in valid_rows]
    teacher_valid_y = [teacher_class_from_score(row.teacher_score) for row in valid_rows]

    model = HistGradientBoostingClassifier(
        max_depth=6,
        learning_rate=0.06,
        max_iter=250,
        random_state=42,
    )
    model.fit(train_x, train_y)
    predicted_classes = [int(value) for value in model.predict(valid_x)]
    predicted_probabilities = [
        [float(item) for item in probabilities]
        for probabilities in model.predict_proba(valid_x)
    ]
    class_labels = [int(value) for value in getattr(model, "classes_", [0, 1, 2])]

    metrics = {
        "accuracy": round(accuracy_score(valid_y, predicted_classes), 4),
        "teacher_accuracy": round(accuracy_score(valid_y, teacher_valid_y), 4),
        "log_loss": round(multiclass_log_loss(valid_y, predicted_probabilities, class_labels), 4),
        "row_count": float(len(rows)),
        "validation_rows": float(len(valid_rows)),
    }

    bundle = MatchStateAdjusterModelBundle(
        model=model,
        feature_order=list(LIVE_MATCH_STATE_FEATURE_ORDER),
        model_version="match_state_adjuster_hgbc_v1",
        trained_at=dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        metrics=metrics,
    )
    artifact_path = output_path or default_match_state_adjuster_artifact_path()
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


def score_live_match_state_adjuster_with_bundle(
    state: dict[str, Any],
    bundle: MatchStateAdjusterModelBundle,
) -> MatchStateAdjusterPrediction:
    features = build_live_match_state_features(state)
    row = [features.get(name, 0.0) for name in bundle.feature_order]
    probabilities = [float(value) for value in bundle.model.predict_proba([row])[0]]
    class_labels = infer_class_labels(bundle.model, len(probabilities))
    probability_map = {label: probabilities[index] for index, label in enumerate(class_labels)}
    loss_probability = probability_map.get(0, 0.0)
    draw_probability = probability_map.get(1, 0.0)
    win_probability = probability_map.get(2, 0.0)
    score = safe_bounded_score(win_probability * 100.0 + draw_probability * 50.0)
    completeness = safe_number(state.get("completeness"))
    confidence = max(0.25, min(0.98, max(probabilities) * 0.55 + completeness * 0.45))
    return MatchStateAdjusterPrediction(
        score=round(score, 1),
        confidence=round(confidence, 2),
        win_probability=round(win_probability, 4),
        draw_probability=round(draw_probability, 4),
        loss_probability=round(loss_probability, 4),
        signals=[
            f"modelo treinado: {bundle.model_version}",
            f"probabilidades W/D/L: {win_probability:.2f}/{draw_probability:.2f}/{loss_probability:.2f}",
            f"xg gap live: {features['xg_gap']:.2f}",
            f"log loss de validação: {bundle.metrics.get('log_loss', 0.0):.2f}",
        ],
    )


@lru_cache(maxsize=2)
def load_match_state_adjuster_model_bundle(path: str | None = None) -> MatchStateAdjusterModelBundle | None:
    artifact_path = Path(path) if path else default_match_state_adjuster_artifact_path()
    if not artifact_path.exists():
        return None
    with artifact_path.open("rb") as handle:
        bundle = pickle.load(handle)
    if not isinstance(bundle, MatchStateAdjusterModelBundle):
        return None
    return bundle


def default_match_state_adjuster_artifact_path() -> Path:
    settings = get_settings()
    return settings.resolved_model_artifacts_dir / "match_state_adjuster_model.pkl"


def teacher_match_state_score(features: dict[str, float]) -> tuple[float, float]:
    score = safe_bounded_score(
        50.0
        + features["score_diff"] * 16.0
        + features["xg_gap"] * 9.0
        + (features["attack_share"] - 0.5) * 28.0
        + features["red_card_diff"] * 7.0
        + features["time_pressure"] * 8.0
    )
    confidence = max(
        0.25,
        min(
            0.97,
            features["completeness"] * 0.6
            + abs(features["score_diff"]) * 0.08
            + abs(features["xg_gap"]) * 0.04,
        ),
    )
    return round(score, 1), round(confidence, 2)


def compute_dangerous_proxy(events: list[MatchStateEvent]) -> float:
    progressive = float(sum(is_progressive_event(item) for item in events))
    on_target = float(sum(is_on_target_shot(item.event_data) for item in events))
    box_entries = float(sum(is_box_entry(item) for item in events))
    return progressive + on_target * 2.0 + box_entries * 1.5


def infer_live_score(
    match_events: list[MatchStateEvent],
    team_id: int,
    current_second: int,
) -> tuple[int, int]:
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


def result_class_for_team(
    *,
    team_id: int,
    home_team_id: int,
    away_team_id: int,
    home_final_score: int,
    away_final_score: int,
) -> int:
    if team_id == home_team_id:
        focus_score = home_final_score
        opponent_score = away_final_score
    elif team_id == away_team_id:
        focus_score = away_final_score
        opponent_score = home_final_score
    else:
        raise ValueError(f"team_id={team_id} nao pertence ao match informado.")
    if focus_score > opponent_score:
        return 2
    if focus_score < opponent_score:
        return 0
    return 1


def teacher_class_from_score(score: float) -> int:
    if score >= 62.0:
        return 2
    if score <= 38.0:
        return 0
    return 1


def infer_class_labels(model: Any, probability_count: int) -> list[int]:
    classes = getattr(model, "classes_", None)
    if classes is None:
        return list(range(probability_count))
    return [int(value) for value in classes]


def is_progressive_event(event: MatchStateEvent) -> bool:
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


def is_box_entry(event: MatchStateEvent) -> bool:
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


def accuracy_score(y_true: list[int], y_pred: list[int]) -> float:
    if not y_true:
        return 0.0
    hits = sum(1 for expected, predicted in zip(y_true, y_pred, strict=False) if expected == predicted)
    return hits / len(y_true)


def multiclass_log_loss(
    y_true: list[int],
    probabilities: list[list[float]],
    class_labels: list[int],
) -> float:
    if not y_true:
        return 0.0
    index_map = {label: index for index, label in enumerate(class_labels)}
    epsilon = 1e-15
    total = 0.0
    for expected, row in zip(y_true, probabilities, strict=False):
        probability = row[index_map.get(expected, 0)] if row else epsilon
        total += -math.log(max(epsilon, min(1.0 - epsilon, probability)))
    return total / len(y_true)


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
