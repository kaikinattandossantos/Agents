from __future__ import annotations

import datetime as dt
import unittest
from unittest.mock import patch

from app.ml.player_form_index import (
    LIVE_PLAYER_FORM_FEATURE_ORDER,
    PlayerFormEvent,
    PlayerFormIndexModelBundle,
    build_live_player_form_features,
    build_player_form_training_rows,
    score_live_player_form_index_with_bundle,
)
from app.repositories.live import PlayerBaseline
from app.schemas.live import LiveIncidentRead
from app.services.live_analysis import ModelDefinition, build_model_card


class _FakeModel:
    def __init__(self, value: float) -> None:
        self.value = value
        self.last_matrix = None

    def predict(self, matrix):
        self.last_matrix = matrix
        return [self.value]


class PlayerFormIndexLiveFeatureTests(unittest.TestCase):
    def test_build_live_player_form_features_uses_player_and_team_context(self) -> None:
        state = {
            "minute": 62,
            "score_diff": 1,
            "focus_live_xg_proxy": 1.4,
            "opponent_live_xg_proxy": 0.9,
            "focus_attack_intensity": 90.0,
            "opponent_attack_intensity": 60.0,
            "focus_player_recent_mentions": 2,
            "focus_stats": {
                "on_target": 3,
                "off_target": 1,
                "dangerous_attacks": 24,
                "possession_rt": 57,
            },
            "focus_player_profile": PlayerBaseline(
                local_player_id=7,
                local_player_name="Bukayo Saka",
                match_sample=18,
                avg_shots=2.3,
                avg_xg=0.28,
                avg_progressive_actions=6.1,
                avg_pressures=1.7,
                avg_cards=0.15,
                note=None,
            ),
            "recent_incidents": [
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Martin Odegaard", text=""),
                LiveIncidentRead(kind="incident", team_name="Man City", player_name="Erling Haaland", text=""),
            ],
            "focus_team_name": "Arsenal",
            "completeness": 0.88,
        }

        features = build_live_player_form_features(state)

        self.assertEqual(features["minute"], 62.0)
        self.assertAlmostEqual(features["xg_gap"], 0.5)
        self.assertEqual(features["recent_focus_count"], 3.0)
        self.assertEqual(features["focus_player_recent_mentions"], 2.0)
        self.assertEqual(features["player_avg_progressive_actions"], 6.1)
        self.assertGreater(features["attack_share"], 0.5)


class PlayerFormIndexSnapshotTests(unittest.TestCase):
    def test_build_player_form_training_rows_generates_features_teacher_and_future_target(self) -> None:
        events = [
            PlayerFormEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                team_id=100,
                player_id=7,
                minute=10,
                second=0,
                location_x=40.0,
                location_y=30.0,
                under_pressure=False,
                event_data={"pass": {"end_location": [65, 35]}},
            ),
            PlayerFormEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                team_id=100,
                player_id=8,
                minute=11,
                second=10,
                location_x=55.0,
                location_y=40.0,
                under_pressure=False,
                event_data={},
            ),
            PlayerFormEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                team_id=100,
                player_id=7,
                minute=12,
                second=0,
                location_x=96.0,
                location_y=40.0,
                under_pressure=False,
                event_data={"shot": {"statsbomb_xg": 0.15, "outcome": {"name": "Saved"}}},
            ),
            PlayerFormEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                team_id=100,
                player_id=7,
                minute=13,
                second=0,
                location_x=50.0,
                location_y=28.0,
                under_pressure=True,
                event_data={"carry": {"end_location": [74, 24]}},
            ),
            PlayerFormEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                team_id=100,
                player_id=9,
                minute=14,
                second=0,
                location_x=98.0,
                location_y=42.0,
                under_pressure=False,
                event_data={"shot": {"statsbomb_xg": 0.30, "outcome": {"name": "Goal"}}},
            ),
            PlayerFormEvent(
                match_id=1,
                match_date=dt.date(2024, 5, 1),
                team_id=200,
                player_id=20,
                minute=14,
                second=30,
                location_x=40.0,
                location_y=35.0,
                under_pressure=False,
                event_data={"pass": {"end_location": [48, 38]}},
            ),
        ]
        baselines = {
            7: PlayerBaseline(7, "Bukayo Saka", 12, 1.8, 0.22, 4.5, 1.2, 0.1, None),
            8: PlayerBaseline(8, "Martin Odegaard", 12, 1.6, 0.18, 4.8, 1.4, 0.1, None),
            9: PlayerBaseline(9, "Kai Havertz", 12, 2.0, 0.30, 2.3, 0.8, 0.1, None),
        }

        rows = build_player_form_training_rows(events, player_baselines=baselines, horizon_seconds=180, sample_every_n_events=1)

        self.assertGreaterEqual(len(rows), 3)
        saka_rows = [row for row in rows if row.player_id == 7]
        self.assertTrue(saka_rows)
        target_row = saka_rows[1]
        self.assertGreaterEqual(target_row.player_events_last_5m, 2.0)
        self.assertGreater(target_row.teacher_form_score, 48.0)
        self.assertGreater(target_row.future_form_score, 50.0)
        self.assertEqual(target_row.above_form_baseline, 1)


class PlayerFormIndexPredictionTests(unittest.TestCase):
    def test_score_live_player_form_index_with_bundle_uses_trained_model_output(self) -> None:
        state = {
            "minute": 70,
            "score_diff": 0,
            "focus_live_xg_proxy": 1.1,
            "opponent_live_xg_proxy": 0.7,
            "focus_attack_intensity": 88.0,
            "opponent_attack_intensity": 77.0,
            "focus_player_recent_mentions": 3,
            "focus_stats": {
                "on_target": 4,
                "off_target": 2,
                "dangerous_attacks": 29,
                "possession_rt": 54,
            },
            "focus_player_profile": PlayerBaseline(7, "Bukayo Saka", 18, 2.1, 0.26, 5.8, 1.9, 0.2, None),
            "recent_incidents": [
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
            ],
            "focus_team_name": "Arsenal",
            "completeness": 0.84,
        }
        bundle = PlayerFormIndexModelBundle(
            model=_FakeModel(66.4),
            feature_order=[
                "minute",
                "score_diff",
                "xg_gap",
                "recent_focus_count",
                "focus_player_recent_mentions",
                "focus_on_target",
                "focus_off_target",
                "focus_dangerous_attacks",
                "focus_possession",
                "attack_share",
                "player_avg_shots",
                "player_avg_xg",
                "player_avg_progressive_actions",
                "player_avg_pressures",
                "player_avg_cards",
                "completeness",
            ],
            model_version="teste",
            trained_at="2026-03-23T10:00:00Z",
            metrics={"mae": 4.2},
        )

        prediction = score_live_player_form_index_with_bundle(state, bundle)

        self.assertEqual(prediction.score, 66.4)
        self.assertGreaterEqual(prediction.confidence, 0.6)
        self.assertIn("modelo treinado", prediction.signals[0])
        self.assertEqual(len(bundle.model.last_matrix[0]), len(bundle.feature_order))

    def test_build_model_card_uses_ml_prediction_when_bundle_is_available(self) -> None:
        state = {
            "minute": 70,
            "score_diff": 0,
            "focus_live_xg_proxy": 1.1,
            "opponent_live_xg_proxy": 0.7,
            "focus_attack_intensity": 88.0,
            "opponent_attack_intensity": 77.0,
            "focus_player_recent_mentions": 3,
            "focus_stats": {
                "on_target": 4,
                "off_target": 2,
                "dangerous_attacks": 29,
                "possession_rt": 54,
                "attacks": 60,
                "corners": 5,
                "yellowcards": 1,
                "redcards": 0,
                "substitutions": 2,
                "saves": 1,
            },
            "opponent_stats": {
                "on_target": 2,
                "dangerous_attacks": 23,
                "yellowcards": 2,
                "redcards": 0,
            },
            "focus_player_profile": PlayerBaseline(7, "Bukayo Saka", 18, 2.1, 0.26, 5.8, 1.9, 0.2, None),
            "focus_baseline": type("TeamBaselineStub", (), {"avg_shots_for": None, "avg_xg_for": None, "avg_progressive_actions": None, "avg_pressures": None, "avg_cards": None, "avg_ball_recoveries": None, "win_rate": 0.6, "match_sample": 10})(),
            "opponent_baseline": type("TeamBaselineStub", (), {"win_rate": 0.5})(),
            "recent_incidents": [
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
            ],
            "focus_team_name": "Arsenal",
            "completeness": 0.84,
            "focus_score": 1,
            "opponent_score": 1,
            "lineup_focus": {},
        }
        bundle = PlayerFormIndexModelBundle(
            model=_FakeModel(66.4),
            feature_order=list(LIVE_PLAYER_FORM_FEATURE_ORDER),
            model_version="teste",
            trained_at="2026-03-23T10:00:00Z",
            metrics={"mae": 4.2},
        )

        with patch("app.services.live_analysis.load_player_form_index_model_bundle", return_value=bundle):
            card = build_model_card(
                ModelDefinition("player_form_index", "Player Form Index", "Player", "hybrid"),
                state,
            )

        self.assertEqual(card.score, 66.4)
        self.assertGreaterEqual(card.confidence, 0.6)
        self.assertIn("modelo treinado", card.signals[0])


if __name__ == "__main__":
    unittest.main()
