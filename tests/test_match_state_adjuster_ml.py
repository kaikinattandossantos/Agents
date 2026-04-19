from __future__ import annotations

import datetime as dt
import unittest
from unittest.mock import patch

from app.ml.match_state_adjuster import (
    LIVE_MATCH_STATE_FEATURE_ORDER,
    MatchStateAdjusterModelBundle,
    MatchStateEvent,
    build_live_match_state_features,
    build_match_state_training_rows,
    score_live_match_state_adjuster_with_bundle,
)
from app.services.live_analysis import ModelDefinition, build_model_card


class _FakeClassifier:
    def __init__(self, probabilities):
        self.probabilities = probabilities
        self.last_matrix = None

    def predict_proba(self, matrix):
        self.last_matrix = matrix
        return [self.probabilities]


class MatchStateAdjusterLiveFeatureTests(unittest.TestCase):
    def test_build_live_match_state_features_uses_score_time_and_context(self) -> None:
        state = {
            "minute": 68,
            "score_diff": 1,
            "focus_side": "away",
            "focus_live_xg_proxy": 1.3,
            "opponent_live_xg_proxy": 0.8,
            "focus_attack_intensity": 92.0,
            "opponent_attack_intensity": 70.0,
            "focus_stats": {
                "on_target": 4,
                "off_target": 2,
                "dangerous_attacks": 28,
                "redcards": 0,
                "possession_rt": 53,
            },
            "opponent_stats": {
                "on_target": 2,
                "off_target": 1,
                "dangerous_attacks": 19,
                "redcards": 1,
                "possession_rt": 47,
            },
            "completeness": 0.87,
        }

        features = build_live_match_state_features(state)

        self.assertEqual(features["minute"], 68.0)
        self.assertEqual(features["score_diff"], 1.0)
        self.assertEqual(features["is_home"], 0.0)
        self.assertAlmostEqual(features["xg_gap"], 0.5)
        self.assertGreater(features["attack_share"], 0.5)
        self.assertEqual(features["red_card_diff"], 1.0)


class MatchStateAdjusterSnapshotTests(unittest.TestCase):
    def test_build_match_state_training_rows_creates_rows_for_both_teams_with_result_labels(self) -> None:
        events = [
            MatchStateEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                home_team_id=100,
                away_team_id=200,
                home_final_score=2,
                away_final_score=1,
                minute=10,
                second=0,
                team_id=100,
                event_index=1,
                event_data={"pass": {"end_location": [65, 35]}},
            ),
            MatchStateEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                home_team_id=100,
                away_team_id=200,
                home_final_score=2,
                away_final_score=1,
                minute=18,
                second=0,
                team_id=100,
                event_index=2,
                event_data={"shot": {"statsbomb_xg": 0.25, "outcome": {"name": "Goal"}}},
            ),
            MatchStateEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                home_team_id=100,
                away_team_id=200,
                home_final_score=2,
                away_final_score=1,
                minute=34,
                second=0,
                team_id=200,
                event_index=3,
                event_data={"shot": {"statsbomb_xg": 0.20, "outcome": {"name": "Goal"}}},
            ),
            MatchStateEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                home_team_id=100,
                away_team_id=200,
                home_final_score=2,
                away_final_score=1,
                minute=76,
                second=0,
                team_id=100,
                event_index=4,
                event_data={"shot": {"statsbomb_xg": 0.31, "outcome": {"name": "Goal"}}},
            ),
        ]

        rows = build_match_state_training_rows(events, sample_every_n_events=1)

        self.assertGreaterEqual(len(rows), 6)
        home_rows = [row for row in rows if row.team_id == 100]
        away_rows = [row for row in rows if row.team_id == 200]
        self.assertTrue(home_rows)
        self.assertTrue(away_rows)
        self.assertIn(2, {row.result_class for row in home_rows})
        self.assertIn(0, {row.result_class for row in away_rows})
        decisive_home_row = home_rows[-1]
        self.assertGreaterEqual(decisive_home_row.score_diff, 1.0)
        self.assertGreater(decisive_home_row.teacher_score, 50.0)


class MatchStateAdjusterPredictionTests(unittest.TestCase):
    def test_score_live_match_state_adjuster_with_bundle_uses_classifier_probabilities(self) -> None:
        state = {
            "minute": 82,
            "score_diff": 1,
            "focus_side": "home",
            "focus_live_xg_proxy": 1.6,
            "opponent_live_xg_proxy": 1.1,
            "focus_attack_intensity": 99.0,
            "opponent_attack_intensity": 76.0,
            "focus_stats": {
                "on_target": 5,
                "off_target": 3,
                "dangerous_attacks": 31,
                "redcards": 0,
                "possession_rt": 55,
            },
            "opponent_stats": {
                "on_target": 3,
                "off_target": 2,
                "dangerous_attacks": 25,
                "redcards": 1,
                "possession_rt": 45,
            },
            "completeness": 0.9,
        }
        bundle = MatchStateAdjusterModelBundle(
            model=_FakeClassifier([0.10, 0.25, 0.65]),
            feature_order=list(LIVE_MATCH_STATE_FEATURE_ORDER),
            model_version="teste_state_v1",
            trained_at="2026-03-23T12:00:00Z",
            metrics={"log_loss": 0.61},
        )

        prediction = score_live_match_state_adjuster_with_bundle(state, bundle)

        self.assertEqual(prediction.score, 77.5)
        self.assertGreaterEqual(prediction.confidence, 0.7)
        self.assertIn("modelo treinado", prediction.signals[0])
        self.assertEqual(len(bundle.model.last_matrix[0]), len(bundle.feature_order))

    def test_build_model_card_uses_ml_prediction_when_bundle_exists(self) -> None:
        state = {
            "minute": 82,
            "score_diff": 1,
            "focus_side": "home",
            "focus_live_xg_proxy": 1.6,
            "opponent_live_xg_proxy": 1.1,
            "focus_attack_intensity": 99.0,
            "opponent_attack_intensity": 76.0,
            "focus_stats": {
                "on_target": 5,
                "off_target": 3,
                "dangerous_attacks": 31,
                "redcards": 0,
                "possession_rt": 55,
                "attacks": 70,
                "corners": 6,
                "yellowcards": 1,
                "substitutions": 3,
                "saves": 2,
            },
            "opponent_stats": {
                "on_target": 3,
                "off_target": 2,
                "dangerous_attacks": 25,
                "redcards": 1,
                "yellowcards": 2,
            },
            "focus_baseline": type("TeamBaselineStub", (), {"avg_shots_for": None, "avg_xg_for": None, "avg_progressive_actions": None, "avg_pressures": None, "avg_cards": None, "avg_ball_recoveries": None, "win_rate": 0.6, "match_sample": 10})(),
            "opponent_baseline": type("TeamBaselineStub", (), {"win_rate": 0.5})(),
            "focus_player_profile": None,
            "completeness": 0.9,
            "focus_score": 2,
            "opponent_score": 1,
            "focus_team_name": "Arsenal",
            "recent_incidents": [],
            "incidents": [],
            "lineup_focus": {},
        }
        bundle = MatchStateAdjusterModelBundle(
            model=_FakeClassifier([0.10, 0.25, 0.65]),
            feature_order=list(LIVE_MATCH_STATE_FEATURE_ORDER),
            model_version="teste_state_v1",
            trained_at="2026-03-23T12:00:00Z",
            metrics={"log_loss": 0.61},
        )

        with patch("app.services.live_analysis.load_match_state_adjuster_model_bundle", return_value=bundle):
            card = build_model_card(
                ModelDefinition("match_state_adjuster", "Match State Adjuster", "Context", "rule-based"),
                state,
            )

        self.assertEqual(card.score, 77.5)
        self.assertIn("modelo treinado", card.signals[0])


if __name__ == "__main__":
    unittest.main()
