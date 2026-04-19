from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from typing import Any

import httpx

from app.core.config import get_settings
from app.schemas.live import (
    LiveContextRead,
    LiveMatchAnalysisRead,
    NarrationTraceRead,
    NarrativeHistoryItemRead,
    NarrativeHistoryResponseRead,
    NarrativeTimelineItemRead,
)


SYSTEM_PROMPT = """
Você é um analista de futebol ao vivo para público leigo.
Transforme sinais estatísticos, alertas e modelos em linguagem simples, natural e curta.
Regras obrigatórias:
- responda em português do Brasil;
- nunca mostre números, percentuais, scores, nomes internos de métricas ou nomes técnicos de modelos no texto final;
- explique o que está acontecendo no lance, por que isso importa e o que tende a acontecer se o ritmo continuar;
- fale como explicação para torcedor comum, não como relatório técnico;
- use apenas o que estiver nos dados recebidos;
- não invente jogador, placar, evento ou previsão fora do snapshot.
""".strip()


TIMELINE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "maxItems": 8,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "minute",
                    "title",
                    "short_text",
                    "tactical_text",
                    "journalistic_text",
                    "tip_text",
                    "next_step",
                    "team_name",
                    "primary_models",
                ],
                "properties": {
                    "minute": {"type": ["integer", "null"]},
                    "title": {"type": "string"},
                    "short_text": {"type": "string"},
                    "tactical_text": {"type": "string"},
                    "journalistic_text": {"type": "string"},
                    "tip_text": {"type": "string"},
                    "next_step": {"type": ["string", "null"]},
                    "team_name": {"type": ["string", "null"]},
                    "primary_models": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
            },
        }
    },
}

NARRATIVE_MODE_FIELDS = {
    "short_text": "short_text",
    "tactical_text": "tactical_text",
    "journalistic_text": "journalistic_text",
    "tip_text": "tip_text",
}
DEFAULT_NARRATIVE_MODE = "short_text"
DEFAULT_DOTENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class OpenAILiveNarrationClient:
    def __init__(
        self,
        *,
        settings_override: dict[str, Any] | None = None,
        dotenv_path: Path | None = None,
        http_post: Any | None = None,
    ) -> None:
        self.settings = get_settings()
        self.settings_override = settings_override or {}
        self.dotenv_path = dotenv_path or DEFAULT_DOTENV_PATH
        self.http_post = http_post or httpx.post

    def generate_timeline(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        openai_api_key = resolve_openai_api_key(
            self.settings_override.get("openai_api_key", self.settings.openai_api_key),
            dotenv_path=self.dotenv_path,
        )
        if not openai_api_key:
            raise RuntimeError("OPENAI_API_KEY nao configurada.")
        openai_model = str(self.settings_override.get("openai_model", self.settings.openai_model))
        reasoning_effort = str(
            self.settings_override.get(
                "live_narration_reasoning_effort",
                self.settings.live_narration_reasoning_effort,
            )
        )
        timeout_seconds = float(
            self.settings_override.get(
                "live_narration_timeout_seconds",
                self.settings.live_narration_timeout_seconds,
            )
        )
        retry_attempts = max(
            1,
            int(
                self.settings_override.get(
                    "live_narration_retry_attempts",
                    self.settings.live_narration_retry_attempts,
                )
            ),
        )
        body = build_openai_request_body(payload, model=openai_model, reasoning_effort=reasoning_effort)
        last_error: Exception | None = None
        for attempt_index in range(retry_attempts):
            attempt_timeout = round(timeout_seconds * (1 + attempt_index * 0.5), 2)
            try:
                response = self.http_post(
                    "https://api.openai.com/v1/responses",
                    headers={
                        "Authorization": f"Bearer {openai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json=body,
                    timeout=attempt_timeout,
                )
                response.raise_for_status()
                payload = response.json()
                text_output = extract_response_text(payload)
                parsed = json.loads(text_output)
                items = parsed.get("items")
                if not isinstance(items, list):
                    raise RuntimeError("Resposta da OpenAI sem items de timeline.")
                return [item for item in items if isinstance(item, dict)]
            except httpx.TimeoutException as exc:
                last_error = exc
                continue
        if last_error is not None:
            raise RuntimeError(
                f"OpenAI timeout apos {retry_attempts} tentativa(s): {last_error}"
            ) from last_error
        raise RuntimeError("Falha desconhecida ao consultar a OpenAI.")


def build_openai_request_body(
    payload: dict[str, Any],
    *,
    model: str,
    reasoning_effort: str,
) -> dict[str, Any]:
    return {
        "model": model,
        "reasoning": {"effort": reasoning_effort},
        "input": [
            {
                "role": "developer",
                "content": [{"type": "input_text", "text": SYSTEM_PROMPT}],
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": build_user_prompt(payload),
                    }
                ],
            },
        ],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "live_match_timeline",
                "strict": True,
                "schema": TIMELINE_SCHEMA,
            }
        },
    }


def build_user_prompt(payload: dict[str, Any]) -> str:
    return (
        "Gere uma timeline editorial curta para o snapshot abaixo. "
        "Use todos os model cards recebidos em `models` e trate `model_overview` como mapa "
        "de prioridade. Priorize lances e tendencias realmente relevantes para o jogo, "
        "sem repetir snapshots parecidos.\n\n"
        + json.dumps(payload, ensure_ascii=False)
    )


class LiveNarrationRepository:
    def __init__(self, sqlite_path: Path) -> None:
        self.sqlite_path = sqlite_path
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.sqlite_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                create table if not exists live_analysis_runs (
                    id integer primary key autoincrement,
                    event_id text not null,
                    focus_team_name text,
                    snapshot_key text not null unique,
                    timer_label text,
                    score_line text,
                    source_payload_json text not null,
                    created_at text not null
                );

                create table if not exists live_model_snapshots (
                    id integer primary key autoincrement,
                    run_id integer not null,
                    event_id text not null,
                    model_name text not null,
                    model_label text not null,
                    category text,
                    mode text,
                    score real,
                    confidence real,
                    status text,
                    trend text,
                    summary text,
                    signals_json text,
                    fallback text,
                    created_at text not null,
                    foreign key(run_id) references live_analysis_runs(id)
                );

                create table if not exists live_timeline_entries (
                    id integer primary key autoincrement,
                    run_id integer not null,
                    event_id text not null,
                    minute integer,
                    title text not null,
                    body text not null,
                    short_text text,
                    tactical_text text,
                    journalistic_text text,
                    tip_text text,
                    next_step text,
                    team_name text,
                    primary_models_json text not null,
                    source text not null,
                    created_at text not null,
                    foreign key(run_id) references live_analysis_runs(id)
                );

                create index if not exists idx_live_analysis_runs_event_id on live_analysis_runs(event_id);
                create index if not exists idx_live_timeline_entries_event_id on live_timeline_entries(event_id);
                create index if not exists idx_live_model_snapshots_event_id on live_model_snapshots(event_id);
                """
            )
            self._ensure_column(connection, "live_timeline_entries", "short_text", "text")
            self._ensure_column(connection, "live_timeline_entries", "tactical_text", "text")
            self._ensure_column(connection, "live_timeline_entries", "journalistic_text", "text")
            self._ensure_column(connection, "live_timeline_entries", "tip_text", "text")

    def _ensure_column(
        self,
        connection: sqlite3.Connection,
        table_name: str,
        column_name: str,
        column_type: str,
    ) -> None:
        columns = {
            row["name"]
            for row in connection.execute(f"pragma table_info({table_name})").fetchall()
        }
        if column_name in columns:
            return
        connection.execute(f"alter table {table_name} add column {column_name} {column_type}")

    def find_run_by_snapshot(self, snapshot_key: str) -> sqlite3.Row | None:
        with self._connect() as connection:
            return connection.execute(
                "select * from live_analysis_runs where snapshot_key = ? limit 1",
                (snapshot_key,),
            ).fetchone()

    def save_analysis(
        self,
        *,
        analysis: LiveMatchAnalysisRead,
        snapshot_key: str,
        timeline_items: list[NarrativeTimelineItemRead],
    ) -> int:
        created_at = utc_now_iso()
        source_payload_json = json.dumps(analysis.model_dump(mode="json"), ensure_ascii=False)
        with self._connect() as connection:
            cursor = connection.execute(
                """
                insert into live_analysis_runs (
                    event_id,
                    focus_team_name,
                    snapshot_key,
                    timer_label,
                    score_line,
                    source_payload_json,
                    created_at
                ) values (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis.header.event_id,
                    analysis.header.focus_team_name,
                    snapshot_key,
                    analysis.header.timer_label,
                    analysis.header.score,
                    source_payload_json,
                    created_at,
                ),
            )
            run_id = int(cursor.lastrowid)
            for card in analysis.model_cards:
                connection.execute(
                    """
                    insert into live_model_snapshots (
                        run_id,
                        event_id,
                        model_name,
                        model_label,
                        category,
                        mode,
                        score,
                        confidence,
                        status,
                        trend,
                        summary,
                        signals_json,
                        fallback,
                        created_at
                    ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        analysis.header.event_id,
                        card.name,
                        card.label,
                        card.category,
                        card.mode,
                        card.score,
                        card.confidence,
                        card.status,
                        card.trend,
                        card.summary,
                        json.dumps(card.signals, ensure_ascii=False),
                        card.fallback,
                        created_at,
                    ),
                )
            for item in timeline_items:
                connection.execute(
                    """
                    insert into live_timeline_entries (
                        run_id,
                        event_id,
                        minute,
                        title,
                        body,
                        short_text,
                        tactical_text,
                        journalistic_text,
                        tip_text,
                        next_step,
                        team_name,
                        primary_models_json,
                        source,
                        created_at
                    ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        analysis.header.event_id,
                        item.minute,
                        item.title,
                        item.short_text,
                        item.short_text,
                        item.tactical_text,
                        item.journalistic_text,
                        item.tip_text,
                        item.next_step,
                        item.team_name,
                        json.dumps(item.primary_models, ensure_ascii=False),
                        item.source,
                        created_at,
                    ),
                )
        return run_id

    def list_timeline_for_run(self, run_id: int) -> list[NarrativeTimelineItemRead]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                select
                    minute,
                    title,
                    body,
                    short_text,
                    tactical_text,
                    journalistic_text,
                    tip_text,
                    next_step,
                    team_name,
                    primary_models_json,
                    source,
                    created_at
                from live_timeline_entries
                where run_id = ?
                order by id asc
                """,
                (run_id,),
            ).fetchall()
        return [
            NarrativeTimelineItemRead(
                minute=row["minute"],
                title=row["title"],
                short_text=row["short_text"] or row["body"],
                tactical_text=row["tactical_text"] or row["body"],
                journalistic_text=row["journalistic_text"] or row["body"],
                tip_text=row["tip_text"] or row["next_step"] or row["body"],
                next_step=row["next_step"],
                team_name=row["team_name"],
                primary_models=json.loads(row["primary_models_json"] or "[]"),
                source=row["source"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def delete_run(self, run_id: int) -> None:
        with self._connect() as connection:
            connection.execute("delete from live_model_snapshots where run_id = ?", (run_id,))
            connection.execute("delete from live_timeline_entries where run_id = ?", (run_id,))
            connection.execute("delete from live_analysis_runs where id = ?", (run_id,))

    def list_recent_timeline(self, event_id: str, *, limit: int = 18) -> list[NarrativeTimelineItemRead]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                select
                    minute,
                    title,
                    body,
                    short_text,
                    tactical_text,
                    journalistic_text,
                    tip_text,
                    next_step,
                    team_name,
                    primary_models_json,
                    source,
                    created_at
                from live_timeline_entries
                where event_id = ?
                order by id desc
                limit ?
                """,
                (event_id, limit),
            ).fetchall()
        items = [
            NarrativeTimelineItemRead(
                minute=row["minute"],
                title=row["title"],
                short_text=row["short_text"] or row["body"],
                tactical_text=row["tactical_text"] or row["body"],
                journalistic_text=row["journalistic_text"] or row["body"],
                tip_text=row["tip_text"] or row["next_step"] or row["body"],
                next_step=row["next_step"],
                team_name=row["team_name"],
                primary_models=json.loads(row["primary_models_json"] or "[]"),
                source=row["source"],
                created_at=row["created_at"],
            )
            for row in reversed(rows)
        ]
        return items

    def list_recent_history(self, event_id: str, *, limit: int = 12) -> list[NarrativeHistoryItemRead]:
        return self.list_history_page(
            event_id,
            mode=DEFAULT_NARRATIVE_MODE,
            before=None,
            limit=limit,
        )

    def list_history_page(
        self,
        event_id: str,
        *,
        mode: str,
        before: str | None,
        limit: int,
    ) -> list[NarrativeHistoryItemRead]:
        where_clauses = ["r.event_id = ?"]
        parameters: list[Any] = [event_id]
        if before:
            where_clauses.append("r.created_at < ?")
            parameters.append(before)
        parameters.append(max(limit * 4, limit))
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                select
                    r.created_at,
                    r.timer_label,
                    r.score_line,
                    r.focus_team_name,
                    t.title,
                    coalesce(t.short_text, t.body) as short_text,
                    coalesce(t.tactical_text, t.body) as tactical_text,
                    coalesce(t.journalistic_text, t.body) as journalistic_text,
                    coalesce(t.tip_text, t.next_step, t.body) as tip_text,
                    t.source
                from live_analysis_runs r
                left join live_timeline_entries t
                    on t.id = (
                        select min(t2.id)
                        from live_timeline_entries t2
                        where t2.run_id = r.id
                    )
                where {" and ".join(where_clauses)}
                order by r.id desc
                limit ?
                """,
                tuple(parameters),
            ).fetchall()
        items = [build_history_item(row, mode=mode) for row in rows]
        return dedupe_history_items(items)[:limit]


class LiveNarrationService:
    def __init__(
        self,
        *,
        sqlite_path: Path | None = None,
        client: Any | None = None,
        repository: LiveNarrationRepository | None = None,
    ) -> None:
        settings = get_settings()
        self.sqlite_path = sqlite_path or settings.resolved_live_analysis_sqlite_path
        self.client = client or OpenAILiveNarrationClient()
        self.repository = repository or LiveNarrationRepository(self.sqlite_path)

    def enrich_analysis(self, analysis: LiveMatchAnalysisRead) -> LiveMatchAnalysisRead:
        snapshot_payload = build_narration_payload(analysis)
        narration_trace = build_narration_trace(
            snapshot_payload,
            model_name=self.client.settings_override.get("openai_model", get_settings().openai_model)
            if isinstance(self.client, OpenAILiveNarrationClient)
            else get_settings().openai_model,
            timeout_seconds=float(
                self.client.settings_override.get("live_narration_timeout_seconds", get_settings().live_narration_timeout_seconds)
            )
            if isinstance(self.client, OpenAILiveNarrationClient)
            else get_settings().live_narration_timeout_seconds,
        )
        snapshot_key = build_snapshot_key(snapshot_payload)
        existing_run = self.repository.find_run_by_snapshot(snapshot_key)
        if existing_run is not None:
            existing_timeline = self.repository.list_timeline_for_run(int(existing_run["id"]))
            if existing_timeline and all(item.source == "fallback" for item in existing_timeline):
                self.repository.delete_run(int(existing_run["id"]))
                existing_run = None
        warning_note: str | None = None
        if existing_run is None:
            try:
                raw_items = self.client.generate_timeline(snapshot_payload)
                timeline_items = dedupe_timeline_items(
                    [
                    normalize_timeline_item(item, default_team=analysis.header.focus_team_name, source="openai")
                    for item in raw_items
                    ]
                )
            except Exception as exc:
                warning_note = build_narration_warning(exc)
                timeline_items = dedupe_timeline_items(build_fallback_timeline(analysis))
            run_id = self.repository.save_analysis(
                analysis=analysis,
                snapshot_key=snapshot_key,
                timeline_items=timeline_items,
            )
            current_timeline = self.repository.list_timeline_for_run(run_id)
            narration_trace = narration_trace.model_copy(
                update={
                    "source": current_timeline[0].source if current_timeline else "fallback",
                    "used_ai": bool(current_timeline and current_timeline[0].source != "fallback"),
                    "response_payload": {"items": [item.model_dump(mode="json") for item in current_timeline]},
                    "error": warning_note,
                }
            )
        else:
            current_timeline = self.repository.list_timeline_for_run(int(existing_run["id"]))
            narration_trace = narration_trace.model_copy(
                update={
                    "source": current_timeline[0].source if current_timeline else "fallback",
                    "used_ai": bool(current_timeline and current_timeline[0].source != "fallback"),
                    "cache_hit": True,
                    "response_payload": {"items": [item.model_dump(mode="json") for item in current_timeline]},
                }
            )
        narrative_history = self.repository.list_recent_history(analysis.header.event_id)
        if warning_note:
            context = analysis.context.model_copy(
                update={"warning": join_warning_messages(analysis.context, warning_note)}
            )
        else:
            context = analysis.context
        return analysis.model_copy(
            update={
                "narrative_timeline": current_timeline,
                "narrative_history": narrative_history,
                "narration_trace": narration_trace,
                "context": context,
            }
        )

    def list_history_for_event(
        self,
        event_id: str,
        *,
        mode: str,
        before: str | None,
        limit: int,
    ) -> NarrativeHistoryResponseRead:
        resolved_mode = resolve_narrative_mode(mode)
        normalized_before = normalize_history_cursor(before)
        items = self.repository.list_history_page(
            event_id,
            mode=resolved_mode,
            before=normalized_before,
            limit=limit,
        )
        return NarrativeHistoryResponseRead(
            event_id=event_id,
            mode=resolved_mode,
            before=normalized_before,
            items=items,
        )


def build_narration_payload(analysis: LiveMatchAnalysisRead) -> dict[str, Any]:
    ordered_cards = sorted(
        analysis.model_cards,
        key=lambda card: (status_priority(card.status), card.confidence, card.score),
        reverse=True,
    )
    return {
        "header": {
            "event_id": analysis.header.event_id,
            "league_name": analysis.header.league_name,
            "home_team_name": analysis.header.home_team_name,
            "away_team_name": analysis.header.away_team_name,
            "focus_team_name": analysis.header.focus_team_name,
            "score": analysis.header.score,
            "timer_label": analysis.header.timer_label,
        },
        "alerts": analysis.alerts[:6],
        "incidents": [
            {
                "minute": incident.minute,
                "kind": incident.kind,
                "team_name": incident.team_name,
                "player_name": incident.player_name,
                "text": incident.text,
            }
            for incident in analysis.incidents[:10]
        ],
        "stats": [
            {
                "label": stat.label,
                "focus_value": stat.focus_value,
                "opponent_value": stat.opponent_value,
            }
            for stat in analysis.stats[:12]
        ],
        "model_overview": {
            "total_models": len(analysis.model_cards),
            "status_breakdown": build_status_breakdown(analysis.model_cards),
            "top_models": [
                {
                    "name": card.name,
                    "label": card.label,
                    "status": card.status,
                    "trend": card.trend,
                    "summary": card.summary,
                }
                for card in ordered_cards[:8]
            ],
        },
        "models": [
            {
                "name": card.name,
                "label": card.label,
                "category": card.category,
                "mode": card.mode,
                "score": card.score,
                "confidence": card.confidence,
                "status": card.status,
                "trend": card.trend,
                "summary": card.summary,
                "signals": card.signals[:4],
                "fallback": card.fallback,
            }
            for card in analysis.model_cards
        ],
    }


def build_snapshot_key(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_fallback_timeline(analysis: LiveMatchAnalysisRead) -> list[NarrativeTimelineItemRead]:
    cards = sorted(
        analysis.model_cards,
        key=lambda card: (status_priority(card.status), card.confidence, card.score),
        reverse=True,
    )[:6]
    items: list[NarrativeTimelineItemRead] = []
    for card in cards:
        items.append(
            NarrativeTimelineItemRead(
                minute=extract_match_minute(analysis.header.timer_label),
                title=build_fallback_title(card.label, analysis.header.focus_team_name),
                short_text=build_fallback_body(card, analysis.header.focus_team_name),
                tactical_text=build_fallback_tactical(card, analysis.header.focus_team_name),
                journalistic_text=build_fallback_journalistic(card, analysis.header.focus_team_name),
                tip_text=build_fallback_tip(card, analysis.header.focus_team_name),
                next_step=build_fallback_next_step(card, analysis.header.focus_team_name),
                team_name=analysis.header.focus_team_name,
                primary_models=[card.name],
                source="fallback",
                created_at=utc_now_iso(),
            )
        )
    return items


def normalize_timeline_item(item: dict[str, Any], *, default_team: str, source: str) -> NarrativeTimelineItemRead:
    return NarrativeTimelineItemRead(
        minute=coerce_int_or_none(item.get("minute")),
        title=str(item.get("title") or "Leitura do lance").strip(),
        short_text=str(item.get("short_text") or item.get("body") or "").strip(),
        tactical_text=str(item.get("tactical_text") or item.get("body") or "").strip(),
        journalistic_text=str(item.get("journalistic_text") or item.get("body") or "").strip(),
        tip_text=str(item.get("tip_text") or item.get("next_step") or "").strip(),
        next_step=coerce_string_or_none(item.get("next_step")),
        team_name=coerce_string_or_none(item.get("team_name")) or default_team,
        primary_models=[str(value) for value in item.get("primary_models") or []],
        source=source,
        created_at=utc_now_iso(),
    )


def extract_response_text(payload: dict[str, Any]) -> str:
    text_chunks: list[str] = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "message":
            for content in item.get("content") or []:
                if isinstance(content, dict) and content.get("type") == "output_text":
                    text_chunks.append(str(content.get("text") or ""))
        elif item.get("type") == "output_text":
            text_chunks.append(str(item.get("text") or ""))
    text = "".join(text_chunks).strip()
    if not text:
        raise RuntimeError("Resposta da OpenAI sem output_text.")
    return text


def join_warning_messages(context: LiveContextRead, extra: str) -> str:
    parts = [context.warning, extra]
    return " | ".join(part for part in parts if part)


def status_priority(status: str) -> int:
    mapping = {"hot": 4, "risk": 4, "watch": 3, "ok": 2}
    return mapping.get(status, 1)


def build_fallback_title(model_label: str, team_name: str) -> str:
    return f"{team_name} vive um momento importante"


def build_fallback_body(card: Any, team_name: str) -> str:
    summary = strip_numbers(str(card.summary or ""))
    if summary:
        if team_name.lower() in summary.lower():
            return summary.replace("para " + team_name, f"para {team_name}")
        return f"{team_name} {summary[:1].lower() + summary[1:]}" if summary else f"{team_name} vive um momento importante."
    if card.status in {"hot", "risk"}:
        return f"{team_name} atravessa um trecho de jogo que pede atenção imediata."
    if card.trend == "up":
        return f"{team_name} cresce no lance e deixa a jogada caminhar para uma situação mais perigosa."
    return f"{team_name} segue em um momento de jogo que merece acompanhamento de perto."


def build_fallback_next_step(card: Any, team_name: str) -> str:
    if card.name in {"next_dangerous_event_model", "chance_creation_model", "threat_escalation_model"}:
        return f"Se o ritmo continuar, {team_name} tende a transformar a jogada em finalização ou bola viva na area."
    if card.name == "card_risk_model":
        return f"Se a partida seguir tensa, {team_name} pode entrar em um lance mais duro ou cometer falta perigosa."
    return f"Se o contexto nao mudar, {team_name} deve manter a mesma tendencia nos proximos lances."


def build_fallback_tactical(card: Any, team_name: str) -> str:
    if card.name in {"next_dangerous_event_model", "chance_creation_model", "threat_escalation_model"}:
        return f"{team_name} empurra o bloco rival para tras e deixa o ataque perto da area por mais tempo."
    if card.name == "card_risk_model":
        return f"O jogo fica mais tenso para {team_name}, com maior chance de contato duro e interrupcao da jogada."
    return f"{team_name} mantem a estrutura do momento e repete o mesmo tipo de comportamento tatico."


def build_fallback_journalistic(card: Any, team_name: str) -> str:
    if card.status in {"hot", "risk"}:
        return f"{team_name} vive um trecho quente da partida, daqueles que mudam rapidamente o rumo do lance."
    return f"{team_name} atravessa um momento de jogo que merece leitura atenta no desenrolar da partida."


def build_fallback_tip(card: Any, team_name: str) -> str:
    if card.name in {"next_dangerous_event_model", "chance_creation_model"}:
        return f"Vale acompanhar o ultimo terco, porque e dali que {team_name} parece mais perto de machucar o rival."
    if card.name == "card_risk_model":
        return f"Vale acompanhar faltas e discussoes, porque {team_name} pode entrar em um lance mais nervoso."
    return f"Vale acompanhar a proxima sequencia de posse para ver se {team_name} confirma essa tendencia."


def strip_numbers(text: str) -> str:
    return re.sub(r"\b\d+(?:[.,]\d+)?\b", "", text).replace("  ", " ").strip(" .")


def extract_match_minute(timer_label: str | None) -> int | None:
    if not timer_label:
        return None
    match = re.match(r"(?P<minute>\d+)", timer_label)
    if not match:
        return None
    return int(match.group("minute"))


def coerce_int_or_none(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def coerce_string_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def build_narration_trace(
    request_payload: dict[str, Any],
    *,
    model_name: str,
    timeout_seconds: float,
) -> NarrationTraceRead:
    return NarrationTraceRead(
        provider="openai",
        model=model_name,
        source="openai",
        used_ai=False,
        cache_hit=False,
        timeout_seconds=timeout_seconds,
        developer_prompt=SYSTEM_PROMPT,
        user_prompt=build_user_prompt(request_payload),
        request_payload=request_payload,
        response_payload={},
        error=None,
    )


def read_dotenv_value(key: str, *, dotenv_path: Path | None = None) -> str | None:
    path = dotenv_path or DEFAULT_DOTENV_PATH
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        left, right = stripped.split("=", 1)
        if left.strip() != key:
            continue
        value = right.strip().strip('"').strip("'")
        return value or None
    return None


def resolve_openai_api_key(
    value: str | None,
    *,
    dotenv_path: Path | None = None,
    environment: dict[str, str] | None = None,
) -> str | None:
    env_source = environment if environment is not None else os.environ
    direct = coerce_string_or_none(value) or coerce_string_or_none(env_source.get("OPENAI_API_KEY"))
    if direct:
        return direct
    return read_dotenv_value("OPENAI_API_KEY", dotenv_path=dotenv_path)


def dedupe_timeline_items(items: list[NarrativeTimelineItemRead]) -> list[NarrativeTimelineItemRead]:
    deduped: list[NarrativeTimelineItemRead] = []
    seen: set[tuple[str, str, str, str]] = set()
    for item in items:
        key = (
            item.title.strip().lower(),
            item.short_text.strip().lower(),
            item.team_name.strip().lower() if item.team_name else "",
            item.source.strip().lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def dedupe_history_items(items: list[NarrativeHistoryItemRead]) -> list[NarrativeHistoryItemRead]:
    deduped: list[NarrativeHistoryItemRead] = []
    seen: set[tuple[str, str, str]] = set()
    for item in items:
        key = (
            item.title.strip().lower(),
            item.short_text.strip().lower(),
            item.source.strip().lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def build_status_breakdown(model_cards: list[Any]) -> dict[str, int]:
    breakdown = {"hot": 0, "risk": 0, "watch": 0, "ok": 0}
    for card in model_cards:
        status = str(getattr(card, "status", "ok") or "ok")
        if status not in breakdown:
            breakdown[status] = 0
        breakdown[status] += 1
    return breakdown


def build_narration_warning(exc: Exception) -> str:
    message = strip_numbers(str(exc) or "")
    if message:
        return f"Narrativa por IA indisponivel neste snapshot; usando resumo local. Motivo: {message}."
    return "Narrativa por IA indisponivel neste snapshot; usando resumo local."


def build_history_item(row: sqlite3.Row, *, mode: str) -> NarrativeHistoryItemRead:
    short_text = row["short_text"] or "Sem resumo adicional."
    tactical_text = row["tactical_text"] or short_text
    journalistic_text = row["journalistic_text"] or short_text
    tip_text = row["tip_text"] or short_text
    return NarrativeHistoryItemRead(
        created_at=row["created_at"],
        timer_label=row["timer_label"],
        score_line=row["score_line"],
        focus_team_name=row["focus_team_name"],
        title=row["title"] or "Snapshot narrado",
        short_text=short_text,
        tactical_text=tactical_text,
        journalistic_text=journalistic_text,
        tip_text=tip_text,
        selected_text=select_history_text(
            {
                "short_text": short_text,
                "tactical_text": tactical_text,
                "journalistic_text": journalistic_text,
                "tip_text": tip_text,
            },
            mode=mode,
        ),
        source=row["source"] or "openai",
    )


def select_history_text(item: dict[str, str | None], *, mode: str) -> str:
    resolved_mode = resolve_narrative_mode(mode)
    selected = item.get(resolved_mode)
    return str(selected or item.get(DEFAULT_NARRATIVE_MODE) or "Sem resumo adicional.")


def resolve_narrative_mode(mode: str | None) -> str:
    normalized = coerce_string_or_none(mode)
    if normalized in NARRATIVE_MODE_FIELDS:
        return normalized
    return DEFAULT_NARRATIVE_MODE


def normalize_history_cursor(value: str | None) -> str | None:
    text = coerce_string_or_none(value)
    if not text:
        return None
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Timestamp 'before' inválido. Use ISO-8601.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.UTC)
    return parsed.astimezone(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def utc_now_iso() -> str:
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
