from __future__ import annotations

import argparse

from app.core.logging import configure_logging
from app.services.commands import run_train_card_model


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Treina modelo de card realtime.")
    parser.add_argument("--model", required=True, help="Nome do modelo, ex: next_action_predictor")
    parser.add_argument("--limit-matches", type=int, default=None, help="Limite opcional de partidas.")
    return parser.parse_args()


if __name__ == "__main__":
    configure_logging()
    args = parse_args()
    run_train_card_model(args.model, limit_matches=args.limit_matches)
