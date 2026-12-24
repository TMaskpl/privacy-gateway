from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from importlib.resources import files

from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from privacy_gateway.detectors.ner import NerUnavailable
from privacy_gateway.engine import Engine, InputTooLarge
from privacy_gateway.audit import AuditLog
from privacy_gateway.gateway import create_gateway_router
from privacy_gateway.sessions import SessionLimit, SessionNotFound

log = logging.getLogger("privacy_gateway")


class BodyTooLarge(Exception):
    pass


class BodyLimit:
    """Liczy bajty faktycznie odebrane (także przy Transfer-Encoding: chunked), nie ufa samemu Content-Length."""

    def __init__(self, app, limit_fn) -> None:
        self.app = app
        self.limit_fn = limit_fn

    async def __call__(self, scope, receive, send):
        limit = self.limit_fn() if scope["type"] == "http" else None
        if limit is None:
            return await self.app(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > limit:
            return await _err(413, "input_too_large")(scope, receive, send)
        total = 0
        rejected = False

        async def guarded():
            nonlocal total, rejected
            msg = await receive()
            if msg["type"] == "http.request" and not rejected:
                total += len(msg.get("body", b""))
                if total > limit:
                    rejected = True
                    await _err(413, "input_too_large")(scope, receive, send)  # odpowiedź od razu, treść nie jest czytana dalej
                    return {"type": "http.disconnect"}
            return msg

        async def guarded_send(message):
            if not rejected:  # po odrzuceniu aplikacja nie dopisuje własnej odpowiedzi
                await send(message)

        return await self.app(scope, guarded, guarded_send)


class AnonymizeIn(BaseModel):
    text: str
    session_id: str | None = None


class PreviewIn(BaseModel):
    text: str


class RestoreIn(BaseModel):
    text: str
    session_id: str


def _err(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def create_app(engine: Engine | None = None, upstream_url: str | None = None, http_client_factory=None,
               allow_binary: bool | None = None, audit: AuditLog | None = None,
               block_on_residue: bool | None = None) -> FastAPI:
    """Bez przekazanego silnika buduje go ze zmiennych środowiskowych przy starcie (błąd = kontener nie wstaje)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "engine", None) is None:
            app.state.engine = Engine.from_env()
        yield

    app = FastAPI(title="Privacy Gateway", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.engine = engine
    app.state.audit = audit if audit is not None else AuditLog.from_env()
    app.include_router(create_gateway_router(os.environ.get("PG_UPSTREAM_URL", "") if upstream_url is None else upstream_url,
                                             http_client_factory,
                                             (os.environ.get("PG_ALLOW_BINARY", "").lower() in ("1", "true", "yes")
                                              if allow_binary is None else allow_binary),
                                             (os.environ.get("PG_BLOCK_ON_RESIDUE", "").lower() in ("1", "true", "yes")
                                              if block_on_residue is None else block_on_residue)))

    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:  # noqa: BLE001
            # Nie rzucamy dalej: uvicorn zalogowałby pełny traceback razem z komunikatem (mógłby zawierać treść).
            log.error("internal_error %s", type(exc).__name__)
            return _err(500, "internal_error")

    def _audit(request: Request, status: int, error: str, **extra) -> None:
        if app.state.audit:
            app.state.audit.write({"endpoint": request.url.path, "status": status, "error": error,
                                   "client": request.client.host if request.client else None, **extra})

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, __: RequestValidationError):
        _audit(request, 422, "invalid_request")
        return _err(422, "invalid_request")  # domyślna odpowiedź FastAPI odsyła przesłaną wartość

    @app.exception_handler(BodyTooLarge)
    async def _body_too_large(request: Request, __: BodyTooLarge):
        _audit(request, 413, "input_too_large")
        return _err(413, "input_too_large")

    @app.exception_handler(InputTooLarge)
    async def _too_large(request: Request, __: InputTooLarge):
        _audit(request, 413, "input_too_large")
        return _err(413, "input_too_large")

    @app.exception_handler(NerUnavailable)
    async def _ner(request: Request, __: NerUnavailable):
        _audit(request, 503, "ner_unavailable")
        return _err(503, "ner_unavailable")

    @app.exception_handler(SessionNotFound)
    async def _session(request: Request, __: SessionNotFound):
        _audit(request, 404, "session_not_found")
        return _err(404, "session_not_found")

    @app.exception_handler(SessionLimit)
    async def _limit(request: Request, __: SessionLimit):
        _audit(request, 429, "too_many_sessions")
        return _err(429, "too_many_sessions")

    @app.post("/anonymize")
    def anonymize(body: AnonymizeIn, request: Request):
        t0 = time.monotonic()
        r = app.state.engine.anonymize(body.text, body.session_id)
        _audit(request, 200, None, received=body.text, masked=r.text, report=r.report, ms=round((time.monotonic() - t0) * 1000))
        return {"text": r.text, "session_id": r.session_id, "report": r.report}

    @app.post("/preview")
    def preview(body: PreviewIn, request: Request):
        r, hits = app.state.engine.anonymize_detailed(body.text)
        _audit(request, 200, None, received=body.text, masked=r.text, report=r.report)
        app.state.engine.discard(r.session_id)  # podgląd nie zatrzymuje oryginałów w pamięci
        return {"text": r.text, "spans": hits}

    @app.get("/", response_class=HTMLResponse)
    def index():
        html = files("privacy_gateway").joinpath("static/preview.html").read_text(encoding="utf-8")
        return HTMLResponse(html, headers={
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
                                        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"})

    @app.post("/restore")
    def restore(body: RestoreIn, request: Request):
        out = app.state.engine.restore(body.text, body.session_id)
        _audit(request, 200, None, received_tokens=body.text, returned_restored=out)
        return {"text": out}

    @app.get("/health")
    def health():
        eng = app.state.engine
        return {"status": "ok", "ner": "on" if eng.ner_enabled else "off", "profile": getattr(eng, "profile", "docs"),
                "verifier": "on" if getattr(eng, "verifier_enabled", False) else "off"}

    app.add_middleware(BodyLimit, limit_fn=lambda: (app.state.engine.max_chars * 6 + 4096) if app.state.engine else None)
    return app


app = create_app()
