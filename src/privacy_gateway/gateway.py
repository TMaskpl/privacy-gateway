"""Bramka zgodna z OpenAI Chat Completions: anonimizuje prompt, wysyła do upstream, odtwarza odpowiedź.

Tryb opt-in (PG_UPSTREAM_URL): jedyne miejsce, gdzie kontener łączy się z siecią. Tekst nie jest wysyłany,
dopóki anonimizacja nie zakończy się powodzeniem (fail-closed). Pola spoza białej listy i treści binarne
(obrazy, audio, pliki) są odrzucane, a nie przepuszczane po cichu.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from privacy_gateway.engine import InputTooLarge

logging.getLogger("httpx").setLevel(logging.WARNING)

# Pola najwyższego poziomu: wszystkie są przepuszczane przez anonimizację (liczby i flagi przechodzą bez zmian).
ALLOWED_FIELDS = {
    "model", "messages", "user", "metadata", "tools", "functions", "function_call", "tool_choice", "prediction", "stop",
    "response_format", "web_search_options", "temperature", "top_p", "n", "max_tokens", "max_completion_tokens",
    "presence_penalty", "frequency_penalty", "seed", "logprobs", "top_logprobs", "logit_bias", "parallel_tool_calls",
    "service_tier", "store", "reasoning_effort", "modalities", "audio", "stream_options",
}
_BINARY_KEYS = {"image_url", "input_audio", "file"}
_MAX_DEPTH = 40


class BadRequest(Exception):
    def __init__(self, detail: str) -> None:
        self.detail = detail


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="allow")
    messages: list[dict[str, Any]]
    stream: bool | None = None


def _walk(obj: Any, fn: Callable[[str], str], allow_binary: bool, depth: int = 0, parent: str | None = None) -> Any:
    if depth > _MAX_DEPTH:
        raise BadRequest("too_deep")
    if isinstance(obj, str):
        return fn(obj)
    if isinstance(obj, list):
        return [_walk(x, fn, allow_binary, depth + 1, parent) for x in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in _BINARY_KEYS:
                if not allow_binary:
                    raise BadRequest("binary_content_not_supported")
                out[k] = v
                continue
            new_key = fn(k)  # klucze też mogą nieść dane (np. metadata)
            # nazwa narzędzia/funkcji to identyfikator, nie treść użytkownika
            out[new_key] = v if (k == "name" and parent in ("function", "function_call")) else _walk(v, fn, allow_binary, depth + 1, k)
        return out
    return obj


def _err(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def create_gateway_router(upstream_url: str, client_factory: Callable[[], httpx.Client] | None = None,
                          allow_binary: bool = False) -> APIRouter:
    router = APIRouter()
    base = (upstream_url or "").rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    factory = client_factory or (lambda: httpx.Client(timeout=httpx.Timeout(120.0, connect=10.0)))

    @router.post("/v1/chat/completions")
    def chat_completions(body: ChatIn, request: Request):
        if not base:
            return _err(503, "gateway_not_configured")
        if body.stream:
            return _err(400, "stream_not_supported")
        payload = {"messages": body.messages, **(body.model_extra or {})}
        if any(k not in ALLOWED_FIELDS for k in payload):
            return _err(400, "unsupported_field")
        engine = request.app.state.engine
        sid = engine.anonymize("").session_id  # jedna sesja na żądanie: spójne tokeny w całej rozmowie
        try:
            total = 0

            def anon(s: str) -> str:
                nonlocal total
                total += len(s)
                if total > engine.max_chars:
                    raise InputTooLarge("input_too_large")
                return engine.anonymize(s, sid).text

            try:
                safe = _walk(payload, anon, allow_binary)
            except BadRequest as exc:
                return _err(400, exc.detail)
            headers = {"content-type": "application/json"}
            if auth := request.headers.get("authorization"):
                headers["authorization"] = auth
            try:
                with factory() as client:
                    resp = client.post(f"{base}/v1/chat/completions", json=safe, headers=headers)
                if resp.status_code != 200:
                    return _err(502, "upstream_error")
                data = resp.json()
            except (httpx.HTTPError, ValueError):
                return _err(502, "upstream_error")
            if isinstance(data, dict) and "choices" in data:
                data["choices"] = _walk(data["choices"], lambda s: engine.restore(s, sid), True)
            return JSONResponse(data)
        finally:
            engine.discard(sid)  # oryginały nie zostają w pamięci po zakończeniu żądania

    return router
