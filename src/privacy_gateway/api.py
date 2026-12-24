from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from importlib.resources import files

from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from privacy_gateway.detectors.ner import NerUnavailable
from privacy_gateway.engine import Engine, InputTooLarge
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
               allow_binary: bool | None = None) -> FastAPI:
    """Bez przekazanego silnika buduje go ze zmiennych środowiskowych przy starcie (błąd = kontener nie wstaje)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "engine", None) is None:
            app.state.engine = Engine.from_env()
        yield

    app = FastAPI(title="Privacy Gateway", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.engine = engine
    app.include_router(create_gateway_router(os.environ.get("PG_UPSTREAM_URL", "") if upstream_url is None else upstream_url,
                                             http_client_factory,
                                             (os.environ.get("PG_ALLOW_BINARY", "").lower() in ("1", "true", "yes")
                                              if allow_binary is None else allow_binary)))

    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:  # noqa: BLE001
            # Nie rzucamy dalej: uvicorn zalogowałby pełny traceback razem z komunikatem (mógłby zawierać treść).
            log.error("internal_error %s", type(exc).__name__)
            return _err(500, "internal_error")

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, __: RequestValidationError):
        return _err(422, "invalid_request")  # domyślna odpowiedź FastAPI odsyła przesłaną wartość

    @app.exception_handler(BodyTooLarge)
    async def _body_too_large(_: Request, __: BodyTooLarge):
        return _err(413, "input_too_large")

    @app.exception_handler(InputTooLarge)
    async def _too_large(_: Request, __: InputTooLarge):
        return _err(413, "input_too_large")

    @app.exception_handler(NerUnavailable)
    async def _ner(_: Request, __: NerUnavailable):
        return _err(503, "ner_unavailable")

    @app.exception_handler(SessionNotFound)
    async def _session(_: Request, __: SessionNotFound):
        return _err(404, "session_not_found")

    @app.exception_handler(SessionLimit)
    async def _limit(_: Request, __: SessionLimit):
        return _err(429, "too_many_sessions")

    @app.post("/anonymize")
    def anonymize(body: AnonymizeIn):
        r = app.state.engine.anonymize(body.text, body.session_id)
        return {"text": r.text, "session_id": r.session_id, "report": r.report}

    @app.post("/preview")
    def preview(body: PreviewIn):
        r, hits = app.state.engine.anonymize_detailed(body.text)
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
    def restore(body: RestoreIn):
        return {"text": app.state.engine.restore(body.text, body.session_id)}

    @app.get("/health")
    def health():
        eng = app.state.engine
        return {"status": "ok", "ner": "on" if eng.ner_enabled else "off", "profile": getattr(eng, "profile", "docs")}

    app.add_middleware(BodyLimit, limit_fn=lambda: (app.state.engine.max_chars * 6 + 4096) if app.state.engine else None)
    return app


app = create_app()
