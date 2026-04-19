from __future__ import annotations

import unittest
from unittest.mock import patch

from app.repositories.live import PlayerBaseline, TeamBaseline
from app.schemas.live import LiveIncidentRead
from app.services.live_analysis import MODEL_DEFINITIONS, build_agent_outputs, build_alerts, build_model_cards


def build_audit_state() -> dict[str, object]:
    return {
        "event_id": "evt-audit",
        "focus_side": "home",
        "focus_team_name": "Arsenal",
        "opponent_team_name": "Chelsea",
        "minute": 73,
        "score_diff": 1,
        "focus_score": 1,
        "opponent_score": 0,
        "focus_stats": {
            "possession_rt": 57,
            "attacks": 82,
            "dangerous_attacks": 51,
            "on_target": 6,
            "off_target": 4,
            "corners": 7,
            "yellowcards": 2,
            "redcards": 0,
            "substitutions": 3,
            "saves": 2,
            "fouls": 11,
            "shots_blocked": 3,
            "ball_safe": 18,
        },
        "opponent_stats": {
            "possession_rt": 43,
            "attacks": 63,
            "dangerous_attacks": 28,
            "on_target": 2,
            "off_target": 3,
            "corners": 2,
            "yellowcards": 1,
            "redcards": 0,
            "substitutions": 2,
            "saves": 5,
            "fouls": 14,
            "shots_blocked": 4,
            "ball_safe": 31,
        },
        "focus_attack_intensity": 121.2,
        "opponent_attack_intensity": 64.7,
        "focus_live_xg_proxy": 2.68,
        "opponent_live_xg_proxy": 0.97,
        "momentum_delta": 29.4,
        "focus_baseline": TeamBaseline(
            1,
            "Arsenal",
            10,
            1.8,
            1.0,
            14.0,
            9.5,
            1.7,
            1.1,
            23.0,
            17.0,
            48.0,
            2.1,
            4.6,
            0.6,
            "baseline ok",
        ),
        "opponent_baseline": TeamBaseline(
            2,
            "Chelsea",
            10,
            1.4,
            1.2,
            12.5,
            10.3,
            1.3,
            1.2,
            19.0,
            14.0,
            42.0,
            2.5,
            4.1,
            0.5,
            "baseline ok",
        ),
        "focus_player_profile": PlayerBaseline(
            9,
            "Bukayo Saka",
            12,
            2.4,
            0.31,
            8.0,
            4.2,
            0.1,
            "player ok",
        ),
        "focus_player_name": "Bukayo Saka",
        "focus_player_recent_mentions": 3,
        "incidents": [
            LiveIncidentRead(
                incident_id="1",
                minute=71,
                kind="attack",
                team_name="Arsenal",
                player_name="Bukayo Saka",
                emphasis="hot",
                text="71' - Attack Arsenal",
            ),
            LiveIncidentRead(
                incident_id="2",
                minute=72,
                kind="corner",
                team_name="Arsenal",
                player_name="Martin Odegaard",
                emphasis="watch",
                text="72' - Corner Arsenal",
            ),
        ],
        "recent_incidents": [
            LiveIncidentRead(
                incident_id="1",
                minute=71,
                kind="attack",
                team_name="Arsenal",
                player_name="Bukayo Saka",
                emphasis="hot",
                text="71' - Attack Arsenal",
            ),
            LiveIncidentRead(
                incident_id="2",
                minute=72,
                kind="corner",
                team_name="Arsenal",
                player_name="Martin Odegaard",
                emphasis="watch",
                text="72' - Corner Arsenal",
            ),
        ],
        "lineup_focus": {"formation": "4-3-3", "startinglineup": ["starter"] * 11},
        "selected_inplay": {"time_status": "1"},
        "completeness": 0.95,
        "derived_clock_label": "73:00",
        "local_note": "audit state",
    }


class LiveAnalysisInventoryTests(unittest.TestCase):
    def test_model_definitions_expose_40_unique_runtime_cards(self) -> None:
        names = [definition.name for definition in MODEL_DEFINITIONS]

        self.assertEqual(len(MODEL_DEFINITIONS), 40)
        self.assertEqual(len(set(names)), 40)
        self.assertEqual(names[0], "player_baseline_engine")
        self.assertEqual(names[-1], "second_ball_rebound_model")

    def test_runtime_builds_40_cards_and_10_agents_in_fallback_mode(self) -> None:
        state = build_audit_state()

        with (
            patch("app.services.live_analysis.load_card_model_bundle", return_value=None),
            patch("app.services.live_analysis.load_player_form_index_model_bundle", return_value=None),
            patch("app.services.live_analysis.load_match_state_adjuster_model_bundle", return_value=None),
            patch("app.services.live_analysis.load_horizon_card_model_bundle", return_value=None),
        ):
            cards = build_model_cards(state)
            alerts = build_alerts(state, cards)
            agents = build_agent_outputs(state, cards, alerts, {"h2h": [{}], "home": [{}, {}], "away": []})

        self.assertEqual(len(cards), 40)
        self.assertEqual(len({card.name for card in cards}), 40)
        self.assertEqual(len(agents), 10)
        self.assertEqual(
            [agent.name for agent in agents],
            [
                "orchestrator_agent",
                "match_state_agent",
                "feature_interpretation_agent",
                "narrador_agent",
                "comentarista_estatistico_agent",
                "comentarista_comportamental_agent",
                "tactical_analyst_agent",
                "realtime_alert_agent",
                "context_retrieval_agent",
                "confidence_safety_agent",
            ],
        )
        self.assertTrue(alerts)
        self.assertGreater(cards[0].score, 0)
        self.assertGreater(agents[0].confidence, 0)


if __name__ == "__main__":
    unittest.main()
