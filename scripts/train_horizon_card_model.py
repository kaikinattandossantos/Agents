from __future__ import annotations

import argparse

from app.core.logging import configure_logging
from app.services.commands import run_train_horizon_card_model


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Treina modelo supervisionado de horizonte curto.")
    parser.add_argument("--model", required=True, help="Nome do modelo, ex: next_dangerous_event_model")
    parser.add_argument("--limit-matches", type=int, default=None, help="Limite opcional de partidas.")
    return parser.parse_args()


if __name__ == "__main__":
    configure_logging()
    args = parse_args()
    run_train_horizon_card_model(args.model, limit_matches=args.limit_matches)
