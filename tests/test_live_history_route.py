from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


class _FakeHistoryService:
    def list_history_for_event(
        self,
        event_id: str,
        *,
        mode: str,
        before: str | None,
        limit: int,
    ) -> dict:
        return {
            "event_id": event_id,
            "mode": mode,
            "before": before,
            "items": [
                {
                    "created_at": "2026-03-27T12:30:00Z",
                    "timer_label": "73:00",
                    "score_line": "1-0",
                    "focus_team_name": "Arsenal",
                    "title": "Pressao perto da area",
                    "short_text": "Resumo curto.",
                    "tactical_text": "Resumo tatico.",
                    "journalistic_text": "Resumo jornalistico.",
                    "tip_text": "Resumo com dica.",
                    "selected_text": "Resumo tatico.",
                    "source": "openai",
                }
            ],
        }


class LiveHistoryRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_live_history_route_returns_items_for_event_mode_and_timestamp(self) -> None:
        with patch("app.api.routes.LiveNarrationService", return_value=_FakeHistoryService()):
            response = self.client.get(
                "/api/live/matches/evt-1/history",
                params={"mode": "tactical_text", "before": "2026-03-27T12:40:00Z", "limit": 5},
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["event_id"], "evt-1")
        self.assertEqual(payload["mode"], "tactical_text")
        self.assertEqual(payload["before"], "2026-03-27T12:40:00Z")
        self.assertEqual(len(payload["items"]), 1)
        self.assertEqual(payload["items"][0]["selected_text"], "Resumo tatico.")


if __name__ == "__main__":
    unittest.main()
