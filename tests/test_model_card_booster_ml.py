from __future__ import annotations

import datetime as dt
import unittest
from unittest.mock import patch

from app.ml.model_card_booster import (
    LIVE_CARD_FEATURE_ORDER,
    CardModelBundle,
    CardModelEvent,
    build_card_model_training_rows,
    build_live_card_features,
    score_live_card_model_with_bundle,
)
from app.services.live_analysis import ModelDefinition, build_model_card


class _FakeModel:
    def __init__(self, value: float) -> None:
        self.value = value
        self.last_matrix = None

    def predict(self, matrix):
        self.last_matrix = matrix
        return [self.value]


class CardBoosterFeatureTests(unittest.TestCase):
    def test_build_live_card_features_extracts_realtime_inputs(self) -> None:
        state = {
            "minute": 73,
            "score_diff": 1,
            "focus_score": 2,
            "opponent_score": 1,
            "focus_live_xg_proxy": 1.4,
            "opponent_live_xg_proxy": 0.9,
            "focus_attack_intensity": 95.0,
            "opponent_attack_intensity": 70.0,
            "focus_stats": {
                "on_target": 5,
                "off_target": 3,
                "corners": 6,
                "dangerous_attacks": 31,
                "possession_rt": 56,
                "saves": 2,
                "redcards": 0,
            },
            "opponent_stats": {
                "on_target": 3,
                "dangerous_attacks": 24,
                "redcards": 1,
            },
            "completeness": 0.84,
        }
        features = build_live_card_features(state)
        self.assertEqual(features["minute"], 73.0)
        self.assertAlmostEqual(features["xg_gap"], 0.5)
        self.assertGreater(features["attack_share"], 0.5)
        self.assertEqual(features["red_card_diff"], 1.0)


class CardBoosterSnapshotTests(unittest.TestCase):
    def test_build_card_model_training_rows_generates_teacher_targets(self) -> None:
        events = [
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 10, 0, 10, 1, {"pass": {"end_location": [70, 30]}}, 45.0, 35.0),
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 18, 0, 10, 2, {"shot": {"statsbomb_xg": 0.2, "outcome": {"name": "Saved"}}}, 92.0, 40.0),
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 24, 0, 20, 3, {"shot": {"statsbomb_xg": 0.12, "outcome": {"name": "Off T"}}}, 85.0, 44.0),
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 70, 0, 10, 4, {"shot": {"statsbomb_xg": 0.3, "outcome": {"name": "Goal"}}}, 100.0, 40.0),
        ]
        rows = build_card_model_training_rows("next_action_predictor", events, sample_every_n_events=1)
        self.assertGreaterEqual(len(rows), 4)
        self.assertTrue(all(0 <= row.teacher_score <= 100 for row in rows))


class CardBoosterRuntimeTests(unittest.TestCase):
    def test_score_live_card_model_with_bundle_uses_model_prediction(self) -> None:
        state = {
            "minute": 70,
            "score_diff": 1,
            "focus_score": 2,
            "opponent_score": 1,
            "focus_live_xg_proxy": 1.5,
            "opponent_live_xg_proxy": 1.0,
            "focus_attack_intensity": 92.0,
            "opponent_attack_intensity": 70.0,
            "focus_stats": {"on_target": 5, "off_target": 2, "corners": 5, "dangerous_attacks": 30, "possession_rt": 55, "saves": 1, "redcards": 0},
            "opponent_stats": {"on_target": 2, "dangerous_attacks": 22, "redcards": 0},
            "completeness": 0.9,
        }
        bundle = CardModelBundle(
            model=_FakeModel(71.2),
            feature_order=list(LIVE_CARD_FEATURE_ORDER),
            model_name="next_action_predictor",
            model_version="next_action_predictor_hgbr_v1",
            trained_at="2026-03-26T18:00:00Z",
            metrics={"mae_teacher": 0.5},
        )
        prediction = score_live_card_model_with_bundle("next_action_predictor", state, bundle)
        self.assertEqual(prediction.score, 71.2)
        self.assertGreaterEqual(prediction.confidence, 0.7)
        self.assertEqual(len(bundle.model.last_matrix[0]), len(bundle.feature_order))

    def test_build_model_card_uses_ml_bundle_for_next_action(self) -> None:
        state = {
            "minute": 70,
            "score_diff": 1,
            "focus_score": 2,
            "opponent_score": 1,
            "focus_side": "home",
            "focus_team_name": "Arsenal",
            "focus_live_xg_proxy": 1.5,
            "opponent_live_xg_proxy": 1.0,
            "focus_attack_intensity": 92.0,
            "opponent_attack_intensity": 70.0,
            "focus_stats": {"on_target": 5, "off_target": 2, "corners": 5, "dangerous_attacks": 30, "possession_rt": 55, "saves": 1, "redcards": 0, "attacks": 65, "yellowcards": 1, "substitutions": 2},
            "opponent_stats": {"on_target": 2, "dangerous_attacks": 22, "redcards": 0, "yellowcards": 2},
            "focus_baseline": type("TeamBaselineStub", (), {"avg_shots_for": None, "avg_xg_for": None, "avg_progressive_actions": None, "avg_pressures": None, "avg_cards": None, "avg_ball_recoveries": None, "win_rate": 0.6, "match_sample": 10})(),
            "opponent_baseline": type("TeamBaselineStub", (), {"win_rate": 0.5})(),
            "focus_player_profile": None,
            "focus_player_name": None,
            "focus_player_recent_mentions": 0,
            "completeness": 0.9,
            "recent_incidents": [],
            "incidents": [],
            "lineup_focus": {},
            "momentum_delta": 0.0,
        }
        bundle = CardModelBundle(
            model=_FakeModel(71.2),
            feature_order=list(LIVE_CARD_FEATURE_ORDER),
            model_name="next_action_predictor",
            model_version="next_action_predictor_hgbr_v1",
            trained_at="2026-03-26T18:00:00Z",
            metrics={"mae_teacher": 0.5},
        )
        with patch("app.services.live_analysis.load_card_model_bundle", return_value=bundle):
            card = build_model_card(
                ModelDefinition("next_action_predictor", "Next Action Predictor", "Sequence", "classification"),
                state,
            )
        self.assertEqual(card.score, 71.2)
        self.assertIn("modelo treinado", card.signals[0])


if __name__ == "__main__":
    unittest.main()
