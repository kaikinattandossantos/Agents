from __future__ import annotations

import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import httpx

from app.schemas.live import (
    LiveContextRead,
    LiveIncidentRead,
    LiveMatchAnalysisRead,
    LiveMatchHeaderRead,
    ModelCardRead,
)
from app.services.live_narration import (
    LiveNarrationService,
    OpenAILiveNarrationClient,
    build_narration_payload,
    resolve_openai_api_key,
)


class _FakeNarrationClient:
    def __init__(self) -> None:
        self.calls = 0

    def generate_timeline(self, payload: dict) -> list[dict]:
        self.calls += 1
        return [
            {
                "minute": 73,
                "title": "Pressao perto da area",
                "short_text": "O time empurra o rival para tras e deixa a jogada viva perto do gol.",
                "tactical_text": "O time encurta o campo, prende o rival no proprio terco e abre caminho para atacar por fora.",
                "journalistic_text": "A equipe vive um momento de pressao e deixa a sensacao de que o lance perigoso esta amadurecendo.",
                "tip_text": "Vale acompanhar o lado direito e a bola parada, porque e dali que a jogada parece crescer.",
                "next_step": "Se o ritmo continuar, a chance maior e de sair finalizacao ou escanteio.",
                "team_name": payload["header"]["focus_team_name"],
                "primary_models": ["next_dangerous_event_model", "chance_creation_model"],
            }
        ]


class _FailingNarrationClient:
    def generate_timeline(self, _payload: dict) -> list[dict]:
        raise RuntimeError("OpenAI indisponivel")


class _CapturingHttpxPost:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, url: str, *, headers: dict, json: dict, timeout: float):  # type: ignore[override]
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return _FakeHttpxResponse()


class _FakeHttpxResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return {
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": (
                                '{"items":[{"minute":73,"title":"Leitura principal",'
                                '"short_text":"Resumo curto.","tactical_text":"Resumo tatico.",'
                                '"journalistic_text":"Resumo jornalistico.","tip_text":"Resumo com dica.",'
                                '"next_step":"A jogada pode crescer.","team_name":"Arsenal",'
                                '"primary_models":["next_dangerous_event_model"]}]}'
                            ),
                        }
                    ],
                }
            ]
        }


class _FlakyHttpxPost:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, url: str, *, headers: dict, json: dict, timeout: float):  # type: ignore[override]
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        if len(self.calls) == 1:
            raise httpx.ReadTimeout("The read operation timed out.")
        return _FakeHttpxResponse()


def build_analysis() -> LiveMatchAnalysisRead:
    return LiveMatchAnalysisRead(
        header=LiveMatchHeaderRead(
            event_id="evt-1",
            home_team_name="Arsenal",
            away_team_name="Chelsea",
            focus_team_name="Arsenal",
            focus_side="home",
            score="1-0",
            time_status="1",
            timer_label="73:00",
            league_name="Premier League",
        ),
        stats=[],
        incidents=[
            LiveIncidentRead(
                incident_id="inc-1",
                minute=72,
                kind="attack",
                team_name="Arsenal",
                player_name="Saka",
                emphasis="hot",
                text="Ataque perigoso pela direita.",
            )
        ],
        alerts=["Arsenal pressiona e mantem o rival recuado."],
        model_cards=[
            ModelCardRead(
                name="next_dangerous_event_model",
                label="Next Dangerous Event",
                category="Realtime",
                mode="classification",
                score=82.0,
                confidence=0.86,
                status="hot",
                trend="up",
                summary="A pressao atual aumenta o risco de um lance perigoso.",
                signals=["modelo ativo", "pressao ofensiva"],
            ),
            ModelCardRead(
                name="chance_creation_model",
                label="Chance Creation Model",
                category="Attack",
                mode="classification",
                score=75.0,
                confidence=0.8,
                status="watch",
                trend="up",
                summary="O time cria jogadas em zona ofensiva com frequencia.",
                signals=["corners", "entradas na area"],
            ),
        ],
        agent_outputs=[],
        context=LiveContextRead(stale=False, warning=None),
    )


class LiveNarrationServiceTests(unittest.TestCase):
    def test_enrich_analysis_persists_timeline_and_model_rows_in_sqlite(self) -> None:
        analysis = build_analysis()
        with tempfile.TemporaryDirectory() as tempdir:
            sqlite_path = Path(tempdir) / "timeline.sqlite3"
            client = _FakeNarrationClient()
            service = LiveNarrationService(sqlite_path=sqlite_path, client=client)

            enriched = service.enrich_analysis(analysis)

            self.assertEqual(client.calls, 1)
            self.assertEqual(len(enriched.narrative_timeline), 1)
            self.assertEqual(enriched.narrative_timeline[0].title, "Pressao perto da area")
            self.assertIn("empurra o rival", enriched.narrative_timeline[0].short_text)
            self.assertIn("encurta o campo", enriched.narrative_timeline[0].tactical_text)
            self.assertIsNotNone(enriched.narration_trace)
            self.assertTrue(enriched.narration_trace.used_ai)
            self.assertEqual(enriched.narration_trace.source, "openai")
            self.assertEqual(enriched.narration_trace.request_payload["model_overview"]["total_models"], 2)
            self.assertEqual(len(enriched.narrative_history), 1)
            self.assertEqual(enriched.narrative_history[0].timer_label, "73:00")
            self.assertIn("encurta o campo", enriched.narrative_history[0].tactical_text)
            self.assertTrue(enriched.narrative_history[0].tip_text)

            with sqlite3.connect(sqlite_path) as connection:
                run_count = connection.execute("select count(*) from live_analysis_runs").fetchone()[0]
                model_count = connection.execute("select count(*) from live_model_snapshots").fetchone()[0]
                timeline_count = connection.execute("select count(*) from live_timeline_entries").fetchone()[0]

            self.assertEqual(run_count, 1)
            self.assertEqual(model_count, 2)
            self.assertEqual(timeline_count, 1)

    def test_enrich_analysis_reuses_cached_snapshot_without_second_openai_call(self) -> None:
        analysis = build_analysis()
        with tempfile.TemporaryDirectory() as tempdir:
            sqlite_path = Path(tempdir) / "timeline.sqlite3"
            client = _FakeNarrationClient()
            service = LiveNarrationService(sqlite_path=sqlite_path, client=client)

            first = service.enrich_analysis(analysis)
            second = service.enrich_analysis(analysis)

            self.assertEqual(client.calls, 1)
            self.assertEqual(len(first.narrative_timeline), 1)
            self.assertEqual(len(second.narrative_timeline), 1)
            self.assertEqual(len(second.narrative_history), 1)

    def test_enrich_analysis_falls_back_to_local_timeline_when_client_fails(self) -> None:
        analysis = build_analysis()
        with tempfile.TemporaryDirectory() as tempdir:
            sqlite_path = Path(tempdir) / "timeline.sqlite3"
            service = LiveNarrationService(sqlite_path=sqlite_path, client=_FailingNarrationClient())

            enriched = service.enrich_analysis(analysis)

            self.assertGreaterEqual(len(enriched.narrative_timeline), 1)
            self.assertIn("Arsenal", enriched.narrative_timeline[0].short_text)
            self.assertTrue(enriched.narrative_timeline[0].tip_text)
            self.assertEqual(enriched.narration_trace.source, "fallback")
            self.assertFalse(enriched.narration_trace.used_ai)
            self.assertIn("OpenAI indisponivel", enriched.narration_trace.error or "")

    def test_enrich_analysis_keeps_current_timeline_singular_and_deduplicates_history(self) -> None:
        analysis = build_analysis()
        next_analysis = analysis.model_copy(
            update={
                "header": analysis.header.model_copy(update={"timer_label": "74:00"}),
                "alerts": ["Arsenal segue no campo de ataque."],
            }
        )
        with tempfile.TemporaryDirectory() as tempdir:
            sqlite_path = Path(tempdir) / "timeline.sqlite3"
            client = _FakeNarrationClient()
            service = LiveNarrationService(sqlite_path=sqlite_path, client=client)

            first = service.enrich_analysis(analysis)
            second = service.enrich_analysis(next_analysis)
            history = service.list_history_for_event("evt-1", mode="short_text", before=None, limit=10)

            self.assertEqual(client.calls, 2)
            self.assertEqual(len(first.narrative_timeline), 1)
            self.assertEqual(len(second.narrative_timeline), 1)
            self.assertEqual(len(history.items), 1)
            self.assertEqual(history.items[0].title, "Pressao perto da area")

    def test_enrich_analysis_retries_openai_after_cached_fallback_snapshot(self) -> None:
        analysis = build_analysis()
        with tempfile.TemporaryDirectory() as tempdir:
            sqlite_path = Path(tempdir) / "timeline.sqlite3"
            failing_service = LiveNarrationService(sqlite_path=sqlite_path, client=_FailingNarrationClient())
            recovered_client = _FakeNarrationClient()
            recovered_service = LiveNarrationService(sqlite_path=sqlite_path, client=recovered_client)

            first = failing_service.enrich_analysis(analysis)
            second = recovered_service.enrich_analysis(analysis)

            self.assertEqual(first.narrative_timeline[0].source, "fallback")
            self.assertEqual(recovered_client.calls, 1)
            self.assertEqual(second.narrative_timeline[0].source, "openai")
            self.assertTrue(second.narration_trace.used_ai)

    def test_build_narration_payload_exposes_all_model_cards_and_model_overview(self) -> None:
        analysis = build_analysis()

        payload = build_narration_payload(analysis)

        self.assertEqual(len(payload["models"]), len(analysis.model_cards))
        self.assertEqual(payload["model_overview"]["total_models"], len(analysis.model_cards))
        self.assertEqual(len(payload["model_overview"]["top_models"]), len(analysis.model_cards))
        self.assertIn("status_breakdown", payload["model_overview"])

    def test_openai_client_reads_api_key_from_dotenv_and_uses_structured_responses_input(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            dotenv_path = Path(tempdir) / ".env"
            dotenv_path.write_text("OPENAI_API_KEY=sk-test-key\n", encoding="utf-8")
            httpx_post = _CapturingHttpxPost()
            client = OpenAILiveNarrationClient(
                settings_override={
                    "openai_api_key": None,
                    "openai_model": "gpt-5.4",
                    "live_narration_reasoning_effort": "low",
                    "live_narration_timeout_seconds": 20.0,
                },
                dotenv_path=dotenv_path,
                http_post=httpx_post,
            )

            with patch.dict("os.environ", {}, clear=True):
                timeline = client.generate_timeline(build_narration_payload(build_analysis()))

            self.assertEqual(len(timeline), 1)
            self.assertEqual(
                resolve_openai_api_key(None, dotenv_path=dotenv_path, environment={}),
                "sk-test-key",
            )
            self.assertEqual(httpx_post.calls[0]["headers"]["Authorization"], "Bearer sk-test-key")
            self.assertEqual(
                httpx_post.calls[0]["json"]["input"][0]["content"][0]["type"],
                "input_text",
            )
            self.assertIn("Use todos os model cards", httpx_post.calls[0]["json"]["input"][1]["content"][0]["text"])

    def test_openai_client_retries_timeout_and_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            dotenv_path = Path(tempdir) / ".env"
            dotenv_path.write_text("OPENAI_API_KEY=sk-test-key\n", encoding="utf-8")
            flaky_post = _FlakyHttpxPost()
            client = OpenAILiveNarrationClient(
                settings_override={
                    "openai_api_key": None,
                    "openai_model": "gpt-5.4",
                    "live_narration_reasoning_effort": "low",
                    "live_narration_timeout_seconds": 5.0,
                    "live_narration_retry_attempts": 2,
                },
                dotenv_path=dotenv_path,
                http_post=flaky_post,
            )

            with patch.dict("os.environ", {}, clear=True):
                timeline = client.generate_timeline(build_narration_payload(build_analysis()))

            self.assertEqual(len(timeline), 1)
            self.assertEqual(len(flaky_post.calls), 2)


if __name__ == "__main__":
    unittest.main()
