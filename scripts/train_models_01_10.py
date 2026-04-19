from __future__ import annotations

from app.core.logging import configure_logging
from app.services.commands import (
    run_train_card_model,
    run_train_match_state_adjuster,
    run_train_player_form_index,
)


if __name__ == "__main__":
    configure_logging()
    run_train_card_model("player_baseline_engine")
    run_train_player_form_index()
    run_train_match_state_adjuster()
    run_train_card_model("next_action_predictor")
    run_train_card_model("next_zone_predictor")
    run_train_card_model("possession_value_engine")
    run_train_card_model("chance_creation_model")
    run_train_card_model("shot_outcome_model")
    run_train_card_model("finishing_oe_model")
    run_train_card_model("goalkeeper_shotstop_model")
