import logging

from fastapi.testclient import TestClient

from privacy_gateway.api import create_app
from privacy_gateway.engine import Engine
from privacy_gateway.sessions import SessionStore
from privacy_gateway.types import Span


class FakeNer:
    def detect(self, text):
        return [Span("OSOBA", 0, 4, "ner", 0.5), Span("OSOBA", 10, 14, "ner", 0.97)]


def client(ner=None, **kw):
    return TestClient(create_app(Engine(ner, SessionStore(), **kw)))


def test_preview_returns_spans_with_scores():
    r = client().post("/preview", json={"text": "PESEL 44051401359"})
    assert r.status_code == 200
    b = r.json()
    assert b["text"] == "PESEL PESEL_001" and "session_id" not in b
    assert b["spans"] == [{"category": "PESEL", "start": 6, "end": 17, "score": 1.0, "uncertain": False, "token": "PESEL_001"}]


def test_uncertain_flag_threshold():
    r = client(FakeNer(), min_score=0.9).post("/preview", json={"text": "Adam i   Beata."})
    flags = [(s["start"], s["uncertain"]) for s in r.json()["spans"]]
    assert flags == [(0, True), (10, False)]


def test_rules_are_never_uncertain():
    r = client(min_score=0.99).post("/preview", json={"text": "tel 600-100-200"})
    assert r.json()["spans"][0]["uncertain"] is False


def test_index_page_has_csp_and_no_external_assets():
    r = client().get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    assert "http://" not in r.text and "https://" not in r.text
    assert "innerHTML" not in r.text  # tekst użytkownika tylko przez textContent


def test_preview_does_not_log_text(caplog):
    caplog.set_level(logging.DEBUG)
    client().post("/preview", json={"text": "PESEL 44051401359 SEKRET"})
    assert "44051401359" not in caplog.text and "SEKRET" not in caplog.text


def test_preview_respects_max_chars():
    r = client(max_chars=5).post("/preview", json={"text": "x" * 6})
    assert r.status_code == 413 and r.json() == {"detail": "input_too_large"}


def test_from_env_min_score():
    assert Engine.from_env({"PG_NER": "off", "PG_MIN_SCORE": "0.8"}).min_score == 0.8
    assert Engine.from_env({"PG_NER": "off"}).min_score == 0.9
