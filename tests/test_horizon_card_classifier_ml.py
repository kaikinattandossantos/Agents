from __future__ import annotations

import datetime as dt
import unittest
from unittest.mock import patch

from app.ml.horizon_card_classifier import (
    HORIZON_CARD_FEATURE_ORDERS,
    HorizonCardModelBundle,
    build_horizon_card_training_rows,
    build_live_horizon_card_features,
    score_live_horizon_card_model_with_bundle,
)
from app.ml.model_card_booster import CardModelEvent
from app.services.live_analysis import ModelDefinition, build_model_card


class _FakeClassifier:
    def __init__(self, positive_probability: float) -> None:
        self.positive_probability = positive_probability
        self.last_matrix = None

    def predict_proba(self, matrix):
        self.last_matrix = matrix
        return [[1.0 - self.positive_probability, self.positive_probability]]


class HorizonCardFeatureTests(unittest.TestCase):
    def test_build_live_horizon_card_features_for_card_risk_uses_discipline_inputs(self) -> None:
        state = {
            "minute": 64,
            "score_diff": -1,
            "focus_score": 0,
            "opponent_score": 1,
            "focus_live_xg_proxy": 0.5,
            "opponent_live_xg_proxy": 1.1,
            "focus_attack_intensity": 54.0,
            "opponent_attack_intensity": 81.0,
            "momentum_delta": -8.0,
            "focus_stats": {
                "on_target": 1,
                "off_target": 3,
                "corners": 2,
                "dangerous_attacks": 18,
                "possession_rt": 41,
                "saves": 2,
                "fouls": 11,
                "yellowcards": 2,
                "redcards": 0,
            },
            "opponent_stats": {
                "on_target": 4,
                "dangerous_attacks": 29,
                "yellowcards": 1,
                "redcards": 0,
            },
            "completeness": 0.82,
        }

        features = build_live_horizon_card_features("card_risk_model", state)

        self.assertEqual(features["focus_fouls"], 11.0)
        self.assertEqual(features["focus_yellow_cards"], 2.0)
        self.assertEqual(features["opponent_card_load"], 1.0)
        self.assertLess(features["momentum_delta"], 0.0)


class HorizonCardSnapshotTests(unittest.TestCase):
    def test_build_horizon_card_training_rows_labels_future_cards(self) -> None:
        events = [
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 8, 0, 10, 1, {"foul_committed": {}}),
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 10, 0, 10, 2, {"pass": {"end_location": [55, 40]}}),
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 12, 0, 10, 3, {"bad_behaviour": {"card": {"name": "Yellow Card"}}}),
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 14, 0, 20, 4, {"pass": {"end_location": [60, 45]}}),
        ]

        rows = build_horizon_card_training_rows(
            "card_risk_model",
            events,
            sample_every_n_events=1,
            label_horizon_seconds=180,
        )

        positive_rows = [row for row in rows if row.team_id == 10 and row.snapshot_second == 600]
        negative_rows = [row for row in rows if row.team_id == 20 and row.snapshot_second == 600]
        self.assertEqual(len(positive_rows), 1)
        self.assertEqual(positive_rows[0].label, 1)
        self.assertEqual(len(negative_rows), 1)
        self.assertEqual(negative_rows[0].label, 0)

    def test_build_horizon_card_training_rows_labels_future_dangerous_events(self) -> None:
        events = [
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 20, 0, 10, 1, {"pass": {"end_location": [70, 30]}}, 52.0, 30.0),
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 21, 0, 10, 2, {"carry": {"end_location": [103, 40]}}, 82.0, 38.0),
            CardModelEvent(1, dt.date(2024, 1, 1), 10, 20, 21, 30, 20, 3, {"pass": {"end_location": [45, 30]}}, 30.0, 28.0),
        ]

        rows = build_horizon_card_training_rows(
            "next_dangerous_event_model",
            events,
            sample_every_n_events=1,
            label_horizon_seconds=90,
        )

        positive_rows = [row for row in rows if row.team_id == 10 and row.snapshot_second == 1200]
        negative_rows = [row for row in rows if row.team_id == 20 and row.snapshot_second == 1200]
        self.assertEqual(len(positive_rows), 1)
        self.assertEqual(positive_rows[0].label, 1)
        self.assertEqual(len(negative_rows), 1)
        self.assertEqual(negative_rows[0].label, 0)


class HorizonCardRuntimeTests(unittest.TestCase):
    def test_score_live_horizon_card_model_with_bundle_uses_classifier_probability(self) -> None:
        state = {
            "minute": 71,
            "score_diff": 0,
            "focus_score": 1,
            "opponent_score": 1,
            "focus_live_xg_proxy": 1.1,
            "opponent_live_xg_proxy": 0.8,
            "focus_attack_intensity": 88.0,
            "opponent_attack_intensity": 74.0,
            "momentum_delta": 12.0,
            "focus_stats": {
                "on_target": 4,
                "off_target": 3,
                "corners": 5,
                "dangerous_attacks": 28,
                "possession_rt": 54,
                "saves": 1,
                "fouls": 9,
                "yellowcards": 1,
                "redcards": 0,
            },
            "opponent_stats": {
                "on_target": 2,
                "dangerous_attacks": 20,
                "yellowcards": 2,
                "redcards": 0,
            },
            "completeness": 0.91,
        }
        bundle = HorizonCardModelBundle(
            model=_FakeClassifier(0.81),
            feature_order=list(HORIZON_CARD_FEATURE_ORDERS["next_dangerous_event_model"]),
            model_name="next_dangerous_event_model",
            model_version="next_dangerous_event_model_hgbc_v1",
            trained_at="2026-03-27T00:00:00Z",
            metrics={"brier": 0.14},
        )

        prediction = score_live_horizon_card_model_with_bundle("next_dangerous_event_model", state, bundle)

        self.assertEqual(prediction.score, 81.0)
        self.assertGreaterEqual(prediction.confidence, 0.7)
        self.assertEqual(len(bundle.model.last_matrix[0]), len(bundle.feature_order))

    def test_build_model_card_uses_ml_bundle_for_card_risk(self) -> None:
        state = {
            "minute": 66,
            "score_diff": -1,
            "focus_score": 0,
            "opponent_score": 1,
            "focus_side": "home",
            "focus_team_name": "Arsenal",
            "focus_live_xg_proxy": 0.7,
            "opponent_live_xg_proxy": 1.2,
            "focus_attack_intensity": 58.0,
            "opponent_attack_intensity": 86.0,
            "momentum_delta": -6.0,
            "focus_stats": {
                "on_target": 2,
                "off_target": 4,
                "corners": 3,
                "dangerous_attacks": 20,
                "possession_rt": 43,
                "saves": 3,
                "fouls": 12,
                "yellowcards": 2,
                "redcards": 0,
                "attacks": 48,
                "substitutions": 2,
            },
            "opponent_stats": {
                "on_target": 5,
                "dangerous_attacks": 31,
                "yellowcards": 1,
                "redcards": 0,
            },
            "focus_baseline": type("TeamBaselineStub", (), {"avg_shots_for": None, "avg_xg_for": None, "avg_progressive_actions": None, "avg_pressures": None, "avg_cards": None, "avg_ball_recoveries": None, "win_rate": 0.55, "match_sample": 10})(),
            "opponent_baseline": type("TeamBaselineStub", (), {"win_rate": 0.5})(),
            "focus_player_profile": None,
            "focus_player_name": None,
            "focus_player_recent_mentions": 0,
            "completeness": 0.88,
            "recent_incidents": [],
            "incidents": [],
            "lineup_focus": {},
        }
        bundle = HorizonCardModelBundle(
            model=_FakeClassifier(0.76),
            feature_order=list(HORIZON_CARD_FEATURE_ORDERS["card_risk_model"]),
            model_name="card_risk_model",
            model_version="card_risk_model_hgbc_v1",
            trained_at="2026-03-27T00:00:00Z",
            metrics={"brier": 0.18},
        )

        with patch("app.services.live_analysis.load_horizon_card_model_bundle", return_value=bundle):
            card = build_model_card(
                ModelDefinition("card_risk_model", "Card Risk", "Discipline", "classification"),
                state,
            )

        self.assertEqual(card.score, 76.0)
        self.assertEqual(card.status, "risk")
        self.assertIn("modelo treinado", card.signals[0])


if __name__ == "__main__":
    unittest.main()
