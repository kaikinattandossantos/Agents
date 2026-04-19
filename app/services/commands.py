from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.ml.match_state_adjuster import (
    build_match_state_events_from_session,
    build_match_state_training_rows,
    default_match_state_adjuster_artifact_path,
    train_match_state_adjuster_model,
)
from app.ml.horizon_card_classifier import (
    HORIZON_CARD_FEATURE_ORDERS,
    build_horizon_card_events_from_session,
    build_horizon_card_training_rows,
    default_horizon_card_model_artifact_path,
    train_horizon_card_model,
)
from app.ml.model_card_booster import (
    BOOSTER_MODEL_NAMES,
    build_card_model_events_from_session,
    build_card_model_training_rows,
    default_card_model_artifact_path,
    train_card_model,
)
from app.ml.player_form_index import (
    build_player_form_events_from_session,
    build_player_form_training_rows,
    default_player_form_index_artifact_path,
    train_player_form_index_model,
)
from app.services.ingestion import ImportOptions, StatsBombImporter, init_db

logger = logging.getLogger(__name__)


def build_options(strict: bool = False) -> ImportOptions:
    settings = get_settings()
    return ImportOptions(
        search_root=settings.resolved_dataset_search_root,
        dataset_root=settings.resolved_dataset_root,
        strict=strict,
        shard_index=settings.import_shard_index,
        shard_count=settings.import_shard_count,
    )


def run_init_db() -> None:
    with SessionLocal() as session:
        init_db(session)
        session.commit()
    logger.info("Database schema created.")


def run_import_competitions(strict: bool = False) -> None:
    _run_import("import_competitions", strict)


def run_import_matches(strict: bool = False) -> None:
    _run_import("import_matches", strict)


def run_import_lineups(strict: bool = False) -> None:
    _run_import("import_lineups", strict)


def run_import_events(strict: bool = False) -> None:
    _run_import("import_events", strict)


def run_import_three_sixty(strict: bool = False) -> None:
    _run_import("import_three_sixty", strict)


def run_import_all(strict: bool = False) -> None:
    _run_import("import_all", strict)


def run_export_player_form_index_dataset(limit_matches: int | None = None) -> Path:
    settings = get_settings()
    output_path = settings.resolved_model_artifacts_dir / "player_form_index_dataset.jsonl"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as session:
        events = build_player_form_events_from_session(session, limit_matches=limit_matches)
        rows = build_player_form_training_rows(events)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row.to_dict(), ensure_ascii=False) + "\n")
    logger.info(
        "Dataset do player_form_index exportado em %s com %s linhas.",
        output_path,
        len(rows),
    )
    return output_path


def run_train_player_form_index(limit_matches: int | None = None) -> dict[str, object]:
    with SessionLocal() as session:
        events = build_player_form_events_from_session(session, limit_matches=limit_matches)
        rows = build_player_form_training_rows(events)
    result = train_player_form_index_model(
        rows,
        output_path=default_player_form_index_artifact_path(),
    )
    logger.info(
        "Modelo treinado do player_form_index salvo em %s. Metricas: %s",
        result["artifact_path"],
        result["metrics"],
    )
    return result


def run_export_card_model_dataset(model_name: str, limit_matches: int | None = None) -> Path:
    if model_name not in BOOSTER_MODEL_NAMES:
        raise ValueError(f"Modelo nao suportado: {model_name}")
    settings = get_settings()
    output_path = settings.resolved_model_artifacts_dir / f"{model_name}_dataset.jsonl"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as session:
        events = build_card_model_events_from_session(session, limit_matches=limit_matches)
        rows = build_card_model_training_rows(model_name, events)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row.to_dict(), ensure_ascii=False) + "\n")
    logger.info("Dataset do %s exportado em %s com %s linhas.", model_name, output_path, len(rows))
    return output_path


def run_train_card_model(model_name: str, limit_matches: int | None = None) -> dict[str, object]:
    if model_name not in BOOSTER_MODEL_NAMES:
        raise ValueError(f"Modelo nao suportado: {model_name}")
    with SessionLocal() as session:
        events = build_card_model_events_from_session(session, limit_matches=limit_matches)
        rows = build_card_model_training_rows(model_name, events)
    result = train_card_model(
        model_name,
        rows,
        output_path=default_card_model_artifact_path(model_name),
    )
    logger.info("Modelo treinado do %s salvo em %s. Metricas: %s", model_name, result["artifact_path"], result["metrics"])
    return result


def run_export_horizon_card_model_dataset(model_name: str, limit_matches: int | None = None) -> Path:
    if model_name not in HORIZON_CARD_FEATURE_ORDERS:
        raise ValueError(f"Modelo nao suportado: {model_name}")
    settings = get_settings()
    output_path = settings.resolved_model_artifacts_dir / f"{model_name}_dataset.jsonl"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as session:
        events = build_horizon_card_events_from_session(session, limit_matches=limit_matches)
        rows = build_horizon_card_training_rows(model_name, events)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row.to_dict(), ensure_ascii=False) + "\n")
    logger.info("Dataset supervisionado do %s exportado em %s com %s linhas.", model_name, output_path, len(rows))
    return output_path


def run_train_horizon_card_model(model_name: str, limit_matches: int | None = None) -> dict[str, object]:
    if model_name not in HORIZON_CARD_FEATURE_ORDERS:
        raise ValueError(f"Modelo nao suportado: {model_name}")
    with SessionLocal() as session:
        events = build_horizon_card_events_from_session(session, limit_matches=limit_matches)
        rows = build_horizon_card_training_rows(model_name, events)
    result = train_horizon_card_model(
        model_name,
        rows,
        output_path=default_horizon_card_model_artifact_path(model_name),
    )
    logger.info(
        "Modelo supervisionado do %s salvo em %s. Metricas: %s",
        model_name,
        result["artifact_path"],
        result["metrics"],
    )
    return result


def run_export_player_baseline_engine_dataset(limit_matches: int | None = None) -> Path:
    return run_export_card_model_dataset("player_baseline_engine", limit_matches=limit_matches)


def run_train_player_baseline_engine(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_card_model("player_baseline_engine", limit_matches=limit_matches)


def run_export_next_action_predictor_dataset(limit_matches: int | None = None) -> Path:
    return run_export_card_model_dataset("next_action_predictor", limit_matches=limit_matches)


def run_train_next_action_predictor(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_card_model("next_action_predictor", limit_matches=limit_matches)


def run_export_next_zone_predictor_dataset(limit_matches: int | None = None) -> Path:
    return run_export_card_model_dataset("next_zone_predictor", limit_matches=limit_matches)


def run_train_next_zone_predictor(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_card_model("next_zone_predictor", limit_matches=limit_matches)


def run_export_possession_value_engine_dataset(limit_matches: int | None = None) -> Path:
    return run_export_card_model_dataset("possession_value_engine", limit_matches=limit_matches)


def run_train_possession_value_engine(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_card_model("possession_value_engine", limit_matches=limit_matches)


def run_export_chance_creation_model_dataset(limit_matches: int | None = None) -> Path:
    return run_export_card_model_dataset("chance_creation_model", limit_matches=limit_matches)


def run_train_chance_creation_model(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_card_model("chance_creation_model", limit_matches=limit_matches)


def run_export_shot_outcome_model_dataset(limit_matches: int | None = None) -> Path:
    return run_export_card_model_dataset("shot_outcome_model", limit_matches=limit_matches)


def run_train_shot_outcome_model(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_card_model("shot_outcome_model", limit_matches=limit_matches)


def run_export_finishing_oe_model_dataset(limit_matches: int | None = None) -> Path:
    return run_export_card_model_dataset("finishing_oe_model", limit_matches=limit_matches)


def run_train_finishing_oe_model(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_card_model("finishing_oe_model", limit_matches=limit_matches)


def run_export_goalkeeper_shotstop_model_dataset(limit_matches: int | None = None) -> Path:
    return run_export_card_model_dataset("goalkeeper_shotstop_model", limit_matches=limit_matches)


def run_train_goalkeeper_shotstop_model(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_card_model("goalkeeper_shotstop_model", limit_matches=limit_matches)


def run_export_card_risk_model_dataset(limit_matches: int | None = None) -> Path:
    return run_export_horizon_card_model_dataset("card_risk_model", limit_matches=limit_matches)


def run_train_card_risk_model(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_horizon_card_model("card_risk_model", limit_matches=limit_matches)


def run_export_next_dangerous_event_model_dataset(limit_matches: int | None = None) -> Path:
    return run_export_horizon_card_model_dataset("next_dangerous_event_model", limit_matches=limit_matches)


def run_train_next_dangerous_event_model(limit_matches: int | None = None) -> dict[str, object]:
    return run_train_horizon_card_model("next_dangerous_event_model", limit_matches=limit_matches)


def run_export_match_state_adjuster_dataset(limit_matches: int | None = None) -> Path:
    settings = get_settings()
    output_path = settings.resolved_model_artifacts_dir / "match_state_adjuster_dataset.jsonl"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as session:
        events = build_match_state_events_from_session(session, limit_matches=limit_matches)
        rows = build_match_state_training_rows(events)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row.to_dict(), ensure_ascii=False) + "\n")
    logger.info(
        "Dataset do match_state_adjuster exportado em %s com %s linhas.",
        output_path,
        len(rows),
    )
    return output_path


def run_train_match_state_adjuster(limit_matches: int | None = None) -> dict[str, object]:
    with SessionLocal() as session:
        events = build_match_state_events_from_session(session, limit_matches=limit_matches)
        rows = build_match_state_training_rows(events)
    result = train_match_state_adjuster_model(
        rows,
        output_path=default_match_state_adjuster_artifact_path(),
    )
    logger.info(
        "Modelo treinado do match_state_adjuster salvo em %s. Metricas: %s",
        result["artifact_path"],
        result["metrics"],
    )
    return result


def _run_import(method_name: str, strict: bool) -> None:
    with SessionLocal() as session:
        importer = StatsBombImporter(session, build_options(strict))
        method = getattr(importer, method_name)
        result = method()
        if not importer.options.commit_each_file:
            session.commit()
        logger.info("Completed %s. Errors: %s", method_name, importer.stats.errors)
