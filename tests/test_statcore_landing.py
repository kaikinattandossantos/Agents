from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from app.main import app


class StatCoreLandingRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_root_serves_statcore_landing_page(self) -> None:
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("StatCore", response.text)
        self.assertIn("Real-Time Sports Prediction", response.text)
        self.assertIn("/assets/statcore-logo.png", response.text)
        self.assertIn("Plataforma de inteligência realtime", response.text)
        self.assertIn("Command center do jogo ao vivo", response.text)
        self.assertIn("Integrações para mídia, trading e operação", response.text)

    def test_statcore_route_serves_statcore_landing_page(self) -> None:
        response = self.client.get("/statcore")

        self.assertEqual(response.status_code, 200)
        self.assertIn("StatCore", response.text)
        self.assertIn("Pipeline vivo de decisão", response.text)
        self.assertIn("Stack analítico para acompanhar partidas ao vivo", response.text)


class StatCoreLandingApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_landing_api_returns_catalog_with_40_models_and_simulation(self) -> None:
        response = self.client.get("/api/statcore/landing")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["brand"]["name"], "StatCore")
        self.assertEqual(payload["brand"]["tagline"], "Real-Time Sports Prediction.")
        self.assertEqual(len(payload["models"]), 40)
        self.assertGreaterEqual(len(payload["simulation"]), 4)
        first_model = payload["models"][0]
        self.assertEqual(first_model["id"], 1)
        self.assertEqual(first_model["name"], "player_baseline_engine")
        self.assertTrue(first_model["what_it_does"])

    def test_access_request_endpoint_accepts_valid_payload(self) -> None:
        response = self.client.post(
            "/api/statcore/access-request",
            json={
                "name": "Alex Souza",
                "email": "alex@example.com",
                "company": "StatCore Labs",
                "team": "Palmeiras",
                "message": "Quero acesso para acompanhar jogos ao vivo.",
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertIn("Alex Souza", payload["summary"])


if __name__ == "__main__":
    unittest.main()
