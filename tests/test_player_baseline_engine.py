from __future__ import annotations

import unittest
from unittest.mock import patch

from app.repositories.live import LiveAnalyticsRepository, PlayerBaseline
from app.schemas.live import LiveIncidentRead
from app.services.live_analysis import ModelDefinition, build_model_card, select_focus_player_profile


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _FakeSession:
    def __init__(self, result_sets):
        self._result_sets = list(result_sets)

    def execute(self, _query):
        if not self._result_sets:
            raise AssertionError("Unexpected query execution")
        return _FakeResult(self._result_sets.pop(0))


class PlayerBaselineRepositoryTests(unittest.TestCase):
    def test_find_best_player_returns_real_baseline_for_similar_name(self) -> None:
        session = _FakeSession(
            [
                [
                    (10, "Bukayo Saka"),
                    (11, "Gabriel Jesus"),
                ],
                [
                    (101, "2024-05-01", 0, 0, False, {"pass": {"end_location": [85, 40]}}),
                    (101, "2024-05-01", 0, 0, True, {"shot": {"statsbomb_xg": 0.20}}),
                    (102, "2024-05-08", 0, 0, False, {"carry": {"end_location": [72, 32]}}),
                    (102, "2024-05-08", 0, 0, False, {"shot": {"statsbomb_xg": 0.10}}),
                ],
            ]
        )
        repository = LiveAnalyticsRepository(session)

        baseline = repository.find_best_player("Saka")

        self.assertEqual(baseline.local_player_id, 10)
        self.assertEqual(baseline.local_player_name, "Bukayo Saka")
        self.assertEqual(baseline.match_sample, 2)
        self.assertIsNotNone(baseline.avg_progressive_actions)
        self.assertGreater(baseline.avg_progressive_actions, 0.0)
        self.assertIsNotNone(baseline.avg_xg)
        self.assertGreater(baseline.avg_xg, 0.0)


class PlayerFocusSelectionTests(unittest.TestCase):
    def test_select_focus_player_profile_prefers_most_mentioned_player_from_focus_team(self) -> None:
        incidents = [
            LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
            LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
            LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Martin Odegaard", text=""),
            LiveIncidentRead(kind="incident", team_name="Man City", player_name="Erling Haaland", text=""),
        ]
        matched_profiles = [
            ("Martin Odegaard", PlayerBaseline(8, "Martin Odegaard", 12, 1.3, 0.18, 4.1, 2.0, 0.2, None)),
            ("Bukayo Saka", PlayerBaseline(7, "Bukayo Saka", 18, 2.4, 0.32, 6.4, 1.6, 0.1, None)),
            ("Erling Haaland", PlayerBaseline(9, "Erling Haaland", 19, 4.3, 0.75, 1.2, 0.9, 0.1, None)),
        ]

        focus_profile, focus_name, mention_count = select_focus_player_profile(
            incidents,
            matched_profiles,
            focus_team_name="Arsenal",
        )

        self.assertEqual(focus_name, "Bukayo Saka")
        self.assertEqual(mention_count, 2)
        self.assertEqual(focus_profile.local_player_id, 7)


class PlayerBaselineEngineCardTests(unittest.TestCase):
    def test_player_baseline_engine_uses_focus_player_mentions_and_baseline_metrics(self) -> None:
        definition = ModelDefinition("player_baseline_engine", "Player Baseline", "Player", "hybrid")
        state = {
            "minute": 62,
            "focus_stats": {
                "possession_rt": 48,
                "attacks": 73,
                "dangerous_attacks": 44,
                "on_target": 3,
                "off_target": 2,
                "corners": 4,
                "yellowcards": 1,
                "redcards": 0,
                "substitutions": 2,
                "saves": 1,
            },
            "opponent_stats": {
                "on_target": 2,
                "dangerous_attacks": 36,
                "yellowcards": 2,
                "redcards": 0,
            },
            "focus_baseline": type("TeamBaselineStub", (), {"avg_shots_for": None, "avg_xg_for": None, "avg_progressive_actions": None, "avg_pressures": None, "avg_cards": None, "avg_ball_recoveries": None, "win_rate": 0.6, "match_sample": 10})(),
            "opponent_baseline": type("TeamBaselineStub", (), {"win_rate": 0.5})(),
            "focus_player_profile": PlayerBaseline(7, "Bukayo Saka", 18, 2.4, 0.32, 6.4, 1.6, 0.1, None),
            "focus_player_name": "Bukayo Saka",
            "focus_player_recent_mentions": 2,
            "completeness": 0.85,
            "focus_attack_intensity": 100.0,
            "opponent_attack_intensity": 80.0,
            "focus_live_xg_proxy": 1.2,
            "opponent_live_xg_proxy": 0.8,
            "score_diff": 0,
            "focus_score": 1,
            "opponent_score": 1,
            "focus_team_name": "Arsenal",
            "recent_incidents": [
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Bukayo Saka", text=""),
                LiveIncidentRead(kind="incident", team_name="Arsenal", player_name="Martin Odegaard", text=""),
            ],
            "incidents": [],
            "lineup_focus": {},
        }

        with patch("app.services.live_analysis.load_card_model_bundle", return_value=None):
            card = build_model_card(definition, state)

        self.assertEqual(card.score, 83.6)
        self.assertIn("Bukayo Saka", card.summary)
        self.assertIn("2 menções", card.signals[0])


if __name__ == "__main__":
    unittest.main()
