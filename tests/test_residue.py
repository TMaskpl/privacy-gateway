import json

import httpx
import pytest
from fastapi.testclient import TestClient

from privacy_gateway.api import create_app
from privacy_gateway.audit import AuditLog
from privacy_gateway.engine import Engine
from privacy_gateway.residue import find_residue
from privacy_gateway.sessions import SessionStore


@pytest.mark.parametrize("text,kind", [
    ("pisz na anna@firma.pl", "e-mail"),
    ("PESEL 44051401359 błąd", "ciąg cyfr"),
    ("konto PL61 1090 1014 0000 0712 1981 2874", "IBAN"),
    ("tel. +48 601 234 567", "ciąg cyfr"),
    ("zadzwoń 601-234-567", "ciąg cyfr"),
])
def test_residue_detects_leftovers(text, kind):
    assert kind in {r["kind"] for r in find_residue(text)}


@pytest.mark.parametrize("text", [
    "OSOBA_001, PESEL PESEL_001, TELEFON_001, IBAN_001, ADRES_001",
    "zamówienie nr 4412 z 3 grudnia 2026, kwota 129,99 zł",
    "log z 2026-12-24 12:30:45 port 51122",
])
def test_residue_ignores_tokens_dates_and_small_numbers(text):
    assert find_residue(text) == []


def test_residue_gives_short_context():
    r = find_residue("Proszę o kontakt pod anna@firma.pl w sprawie reklamacji")[0]
    assert "anna@firma.pl" in r["context"] and len(r["context"]) < 60


def mk(upstream, tmp_path=None):
    factory = lambda: httpx.Client(transport=httpx.MockTransport(upstream))  # noqa: E731
    audit = AuditLog(tmp_path) if tmp_path else None
    return TestClient(create_app(Engine(None, SessionStore()), upstream_url="https://u.example", http_client_factory=factory,
                                 audit=audit), raise_server_exceptions=False)


def ok(req):
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "ok PESEL_001"}}]})


BODY = {"model": "m", "messages": [{"role": "user", "content": "PESEL 44051401359, nr 123456789012"}]}


def test_debug_block_only_on_request():
    c = mk(ok)
    assert "privacy_gateway" not in c.post("/v1/chat/completions", json=BODY).json()
    d = c.post("/v1/chat/completions", json=BODY, headers={"X-PG-Debug": "1"}).json()
    pg = d["privacy_gateway"]
    assert pg["report"] == {"PESEL": 1}
    assert "PESEL_001" in json.dumps(pg["sent"]) and "44051401359" not in json.dumps(pg["sent"])
    assert [r["kind"] for r in pg["residue"]] == ["ciąg cyfr"]
    assert d["choices"][0]["message"]["content"] == "ok 44051401359"


def test_debug_block_has_empty_residue_when_clean():
    d = mk(ok).post("/v1/chat/completions", json={"model": "m", "messages": [{"role": "user", "content": "PESEL 44051401359"}]},
                    headers={"X-PG-Debug": "1"}).json()
    assert d["privacy_gateway"]["residue"] == []


def test_residue_written_to_audit_log(tmp_path):
    mk(ok, tmp_path).post("/v1/chat/completions", json=BODY)
    line = json.loads(next(tmp_path.glob("*.log")).read_text(encoding="utf-8").splitlines()[0])
    assert line["residue"][0]["kind"] == "ciąg cyfr"
