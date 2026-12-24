import logging

import pytest
from fastapi.testclient import TestClient

from privacy_gateway.api import create_app
from privacy_gateway.detectors.ner import NerUnavailable
from privacy_gateway.engine import Engine
from privacy_gateway.sessions import SessionStore


def client(engine=None, **kw):
    engine = engine or Engine(ner=None, store=SessionStore(), **kw)
    return TestClient(create_app(engine), raise_server_exceptions=False)


def test_anonymize_then_restore():
    c = client()
    r = c.post("/anonymize", json={"text": "PESEL 44051401359 i NIP 5260250274"})
    assert r.status_code == 200
    body = r.json()
    assert body["text"] == "PESEL PESEL_001 i NIP NIP_001"
    assert body["report"] == {"PESEL": 1, "NIP": 1}
    back = c.post("/restore", json={"text": "odp: PESEL_001", "session_id": body["session_id"]})
    assert back.status_code == 200 and back.json() == {"text": "odp: 44051401359"}


def test_session_reuse_via_session_id():
    c = client()
    sid = c.post("/anonymize", json={"text": "44051401359"}).json()["session_id"]
    r = c.post("/anonymize", json={"text": "44051401359 5260250274", "session_id": sid}).json()
    assert r["session_id"] == sid and r["text"] == "PESEL_001 NIP_001"


def test_restore_unknown_session_404():
    r = client().post("/restore", json={"text": "OSOBA_001", "session_id": "nie-ma"})
    assert r.status_code == 404 and r.json() == {"detail": "session_not_found"}


def test_anonymize_unknown_session_404():
    r = client().post("/anonymize", json={"text": "x", "session_id": "nie-ma"})
    assert r.status_code == 404


def test_health():
    assert client().get("/health").json() == {"status": "ok", "ner": "off", "profile": "docs", "verifier": "off"}


def test_too_large_413_and_no_echo():
    r = client(max_chars=10).post("/anonymize", json={"text": "SEKRET44051401359"})
    assert r.status_code == 413 and r.json() == {"detail": "input_too_large"}


def test_huge_body_rejected_before_parsing():
    r = client(max_chars=10).post("/anonymize", content=b"{" + b" " * 5000 + b"}", headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_ner_unavailable_503():
    class Broken:
        ner_enabled = True
        max_chars = 1000

        def anonymize(self, text, session_id=None):
            raise NerUnavailable("boom")

    r = client(Broken()).post("/anonymize", json={"text": "Jan Kowalski"})
    assert r.status_code == 503 and r.json() == {"detail": "ner_unavailable"}


def test_validation_error_does_not_echo_input():
    r = client().post("/anonymize", json={"text": 12345, "extra": "SEKRET"})
    assert r.status_code == 422 and "SEKRET" not in r.text and r.json() == {"detail": "invalid_request"}


@pytest.mark.parametrize("path", ["/anonymize", "/restore"])
def test_no_text_in_server_logs(path, caplog):
    caplog.set_level(logging.DEBUG)
    c = client()
    c.post(path, json={"text": "PESEL 44051401359 SEKRET", "session_id": "x"})
    c.post("/anonymize", json={"text": "PESEL 44051401359 SEKRET"})
    assert "44051401359" not in caplog.text and "SEKRET" not in caplog.text


def test_internal_error_hides_details_and_logs_only_type(caplog):
    class Exploding:
        ner_enabled = False
        max_chars = 1000

        def anonymize(self, text, session_id=None):
            raise RuntimeError("SEKRET w wyjatku")

    caplog.set_level(logging.DEBUG)
    r = client(Exploding()).post("/anonymize", json={"text": "x"})
    assert r.status_code == 500 and r.json() == {"detail": "internal_error"}
    assert "SEKRET" not in caplog.text and "RuntimeError" in caplog.text
