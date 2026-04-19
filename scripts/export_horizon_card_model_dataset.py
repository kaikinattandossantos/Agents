from __future__ import annotations

import argparse

from app.core.logging import configure_logging
from app.services.commands import run_export_horizon_card_model_dataset


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exporta dataset supervisionado de um modelo realtime.")
    parser.add_argument("--model", required=True, help="Nome do modelo, ex: card_risk_model")
    parser.add_argument("--limit-matches", type=int, default=None, help="Limite opcional de partidas.")
    return parser.parse_args()


if __name__ == "__main__":
    configure_logging()
    args = parse_args()
    run_export_horizon_card_model_dataset(args.model, limit_matches=args.limit_matches)
