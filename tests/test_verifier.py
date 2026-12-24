import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from privacy_gateway.api import create_app
from privacy_gateway.audit import AuditLog
from privacy_gateway.detectors.ner import NerUnavailable
from privacy_gateway.engine import Engine
from privacy_gateway.sessions import SessionStore
from privacy_gateway.verifier import Verifier, blank_tokens, chunk_text, entities_to_issues

MODEL_DIR = Path(__file__).resolve().parents[1] / "models" / "piitier"
needs_model = pytest.mark.skipif(not (MODEL_DIR / "model_int8.onnx").exists(), reason="brak modelu weryfikatora")


def test_blank_tokens_keeps_offsets():
    t = "Dzień dobry OSOBA_001, tel. TELEFON_002 ok"
    b = blank_tokens(t)
    assert len(b) == len(t) and "OSOBA" not in b and b.startswith("Dzień dobry ") and b.endswith(" ok")


def test_chunk_text_covers_everything_and_splits_on_whitespace():
    t = " ".join(f"słowo{i}" for i in range(2000))
    chunks = chunk_text(t, 500)
    assert all(len(c[1]) <= 500 for c in chunks) and "".join(c[1] for c in chunks) == t
    assert all(t[o:o + len(s)] == s for o, s in chunks)
    assert all(not s.startswith("łowo") for _, s in chunks[1:])  # nie tnie w środku słowa


def test_entities_map_to_readable_issues_and_skip_noise():
    text = "Pan Józef Kowalski mieszka w Gdańsku, kwota 120 zł"
    ents = [("OSOBA", 4, 18), ("MIEJSCOWOSC", 29, 35), ("KWOTA", 42, 48)]
    issues = entities_to_issues(text, ents, ignore=frozenset())
    assert [i["kind"] for i in issues] == ["osoba (weryfikator)"] and "Józef Kowalski" in issues[0]["context"]


def test_ignore_list_suppresses_known_words():
    text = "Wysłał to Hermes wczoraj"
    assert entities_to_issues(text, [("OSOBA", 10, 16)], ignore=frozenset({"hermes"})) == []


def test_verifier_requires_model_files(tmp_path):
    with pytest.raises(NerUnavailable):
        Verifier(tmp_path)


@needs_model
def test_real_model_flags_leftover_person_and_address():
    v = Verifier(MODEL_DIR)
    issues = v.verify("Dzień dobry, nazywam się Józef Kowalski i mieszkam przy ul. Długiej 5, 80-001 Gdańsk.")
    assert any(i["kind"].startswith("osoba") for i in issues)


@needs_model
def test_real_model_quiet_on_properly_masked_text():
    v = Verifier(MODEL_DIR)
    assert v.verify("Dzień dobry, nazywam się OSOBA_001, PESEL PESEL_001, mieszkam przy ADRES_001. Tel. TELEFON_001.") == []
    assert v.verify("Dec 24 05:02 HOST_001 sshd: Failed password for LOGIN_001 from IP_001 port 51122") == []


class FakeVerifier:
    def __init__(self, issues):
        self.issues, self.calls = issues, []

    def verify(self, text):
        self.calls.append(text)
        return list(self.issues)


def test_engine_verify_delegates_and_defaults_to_empty():
    assert Engine(None, SessionStore()).verify("x") == []
    fv = FakeVerifier([{"kind": "osoba (weryfikator)", "context": "Jan"}])
    assert Engine(None, SessionStore(), verifier=fv).verify("x")[0]["kind"] == "osoba (weryfikator)"


def test_from_env_verifier_on_without_model_fails_closed(tmp_path):
    with pytest.raises(NerUnavailable):
        Engine.from_env({"PG_NER": "off", "PG_VERIFIER": "on", "PG_VERIFIER_DIR": str(tmp_path)})


def mk(fv, block=False, tmp_path=None):
    calls = []

    def up(req):
        calls.append(1)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "ok"}}]})

    audit = AuditLog(tmp_path) if tmp_path else None
    app = create_app(Engine(None, SessionStore(), verifier=fv), upstream_url="https://u.example", block_on_residue=block,
                     http_client_factory=lambda: httpx.Client(transport=httpx.MockTransport(up)), audit=audit)
    return TestClient(app, raise_server_exceptions=False), calls


BODY = {"model": "m", "messages": [{"role": "user", "content": "PESEL 44051401359"}]}
ISSUE = {"kind": "osoba (weryfikator)", "context": "…Józef Kowalski…"}


def test_verifier_issue_lands_in_debug_block_but_request_still_goes_upstream():
    fv = FakeVerifier([ISSUE])
    c, calls = mk(fv)
    d = c.post("/v1/chat/completions", json=BODY, headers={"X-PG-Debug": "1"}).json()
    assert d["privacy_gateway"]["residue"] == [ISSUE] and calls == [1]
    assert "44051401359" not in fv.calls[0] and "PESEL_001" in fv.calls[0]  # weryfikator widzi tylko tekst po anonimizacji


def test_block_mode_stops_before_upstream(tmp_path):
    c, calls = mk(FakeVerifier([ISSUE]), block=True, tmp_path=tmp_path)
    r = c.post("/v1/chat/completions", json=BODY)
    assert r.status_code == 422 and r.json() == {"detail": "residue_detected"} and calls == []
    line = json.loads(next(tmp_path.glob("*.log")).read_text(encoding="utf-8").splitlines()[0])
    assert line["status"] == 422 and line["error"] == "residue_detected" and "sent_upstream" not in line


def test_block_mode_passes_clean_text():
    c, calls = mk(FakeVerifier([]), block=True)
    assert c.post("/v1/chat/completions", json=BODY).status_code == 200 and calls == [1]
