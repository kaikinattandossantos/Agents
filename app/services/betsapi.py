from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import logging
from pathlib import Path
import threading
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class BetsApiError(RuntimeError):
    pass


@dataclass(slots=True)
class BetsApiEnvelope:
    payload: dict[str, Any]
    stale: bool = False
    warning: str | None = None
    rate_limited: bool = False


@dataclass(slots=True)
class _CacheEntry:
    payload: dict[str, Any]
    expires_at: float
    cached_at: float


class BetsApiClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.token = settings.api_token
        self.base_url = settings.betsapi_base_url.rstrip("/")
        self.default_cache_ttl_seconds = settings.live_cache_ttl_seconds
        self.fixture_dir = Path(__file__).resolve().parent.parent / "fixtures" / "betsapi"
        self._cache: dict[str, _CacheEntry] = {}
        self._lock = threading.Lock()

    def get_inplay(self, *, sport_id: int = 1) -> BetsApiEnvelope:
        return self._request_json(
            path="/v3/events/inplay",
            params={"sport_id": str(sport_id)},
            ttl_seconds=10,
        )

    def get_event_view(self, event_id: str) -> BetsApiEnvelope:
        return self._request_json(
            path="/v1/event/view",
            params={"event_id": event_id},
            ttl_seconds=6,
        )

    def get_event_history(self, event_id: str, *, qty: int = 10) -> BetsApiEnvelope:
        return self._request_json(
            path="/v1/event/history",
            params={"event_id": event_id, "qty": str(qty)},
            ttl_seconds=120,
        )

    def get_event_lineup(self, event_id: str) -> BetsApiEnvelope:
        return self._request_json(
            path="/v1/event/lineup",
            params={"event_id": event_id},
            ttl_seconds=120,
        )

    def get_fixture_envelope(self, path: str, *, warning: str) -> BetsApiEnvelope | None:
        payload = self._load_fixture(path)
        if payload is None:
            return None
        return BetsApiEnvelope(payload=payload, stale=True, warning=warning)

    def fixture_supports_event(self, event_id: str) -> bool:
        payload = self._load_fixture("/v1/event/view")
        if not payload:
            return False
        results = payload.get("results") or []
        if not results:
            return False
        return str(results[0].get("id")) == str(event_id)

    def _request_json(
        self,
        *,
        path: str,
        params: dict[str, str],
        ttl_seconds: int | None = None,
    ) -> BetsApiEnvelope:
        effective_ttl = ttl_seconds or self.default_cache_ttl_seconds
        cache_key = f"{path}?{urlencode(sorted(params.items()))}"
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached and cached.expires_at > time.time():
                return BetsApiEnvelope(payload=cached.payload)

        if not self.token:
            fixture_payload = self._load_fixture(path)
            if fixture_payload is not None:
                return BetsApiEnvelope(
                    payload=fixture_payload,
                    stale=True,
                    warning="API_TOKEN ausente; usando fixture local da BetsAPI.",
                )
            raise BetsApiError("API_TOKEN is not configured")

        request_params = dict(params)
        request_params["token"] = self.token
        url = f"{self.base_url}{path}?{urlencode(request_params)}"

        try:
            with urlopen(url, timeout=3) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            return self._fallback_or_raise(cache_key, exc, effective_ttl)
        except URLError as exc:
            return self._fallback_or_raise(cache_key, exc, effective_ttl)
        except TimeoutError as exc:
            return self._fallback_or_raise(cache_key, exc, effective_ttl)

        if not isinstance(payload, dict):
            raise BetsApiError(f"Unexpected response shape from {path}")

        with self._lock:
            self._cache[cache_key] = _CacheEntry(
                payload=payload,
                expires_at=time.time() + effective_ttl,
                cached_at=time.time(),
            )
        return BetsApiEnvelope(payload=payload)

    def _fallback_or_raise(
        self,
        cache_key: str,
        error: Exception,
        ttl_seconds: int,
    ) -> BetsApiEnvelope:
        warning: str
        rate_limited = False
        if isinstance(error, HTTPError) and error.code == 429:
            warning = "A BetsAPI respondeu 429; usando cache local se disponivel."
            rate_limited = True
        else:
            warning = f"Falha na BetsAPI: {error}"

        logger.warning("%s [cache_key=%s]", warning, cache_key)

        with self._lock:
            cached = self._cache.get(cache_key)
            if cached:
                cached.expires_at = time.time() + min(ttl_seconds, 10)
                return BetsApiEnvelope(
                    payload=cached.payload,
                    stale=True,
                    warning=warning,
                    rate_limited=rate_limited,
                )

        fixture_payload = self._load_fixture(cache_key.split("?", 1)[0])
        if fixture_payload is not None:
            return BetsApiEnvelope(
                payload=fixture_payload,
                stale=True,
                warning=f"{warning} Fixture local usada como fallback.",
                rate_limited=rate_limited,
            )

        raise BetsApiError(warning) from error

    def _load_fixture(self, path: str) -> dict[str, Any] | None:
        fixture_name = {
            "/v3/events/inplay": "inplay.json",
            "/v1/event/view": "event_view.json",
            "/v1/event/history": "event_history.json",
            "/v1/event/lineup": "event_lineup.json",
        }.get(path)
        if not fixture_name:
            return None
        fixture_path = self.fixture_dir / fixture_name
        if not fixture_path.exists():
            return None
        with fixture_path.open("r", encoding="utf-8") as file_handle:
            return json.load(file_handle)


def build_timer_label(payload: dict[str, Any]) -> str | None:
    timer = payload.get("timer")
    if not isinstance(timer, dict):
        return None
    minute = coerce_int(timer.get("tm"))
    second = coerce_int(timer.get("ts"))
    stage = timer.get("tt")
    if minute is None and second is None:
        return str(stage) if stage is not None else None
    minute_label = f"{minute or 0:02d}"
    second_label = f"{second or 0:02d}"
    if stage is not None:
        return f"{minute_label}:{second_label} ({stage})"
    return f"{minute_label}:{second_label}"


def coerce_int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def coerce_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def epoch_to_iso(value: Any) -> str | None:
    timestamp = coerce_int(value)
    if timestamp is None:
        return None
    return datetime.utcfromtimestamp(timestamp).isoformat() + "Z"
