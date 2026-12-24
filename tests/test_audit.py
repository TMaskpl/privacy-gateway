import json
import os
import stat
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from privacy_gateway.api import create_app
from privacy_gateway.audit import AuditLog
from privacy_gateway.engine import Engine
from privacy_gateway.sessions import SessionStore

NOW = datetime(2026, 12, 24, 12, 30, tzinfo=timezone.utc)
PESEL = "44051401359"


def lines(d, name="20261224.log"):
    return [json.loads(x) for x in (d / name).read_text(encoding="utf-8").splitlines()]


def client(tmp_path, content="full", upstream=None, **kw):
    audit = AuditLog(tmp_path, content=content, clock=lambda: NOW, **kw)
    factory = (lambda: httpx.Client(transport=httpx.MockTransport(upstream))) if upstream else None
    app = create_app(Engine(None, SessionStore()), upstream_url="https://u.example" if upstream else "", http_client_factory=factory,
                     audit=audit)
    return TestClient(app, raise_server_exceptions=False)


def reply(content):
    return lambda req: httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": content}}]})


def test_disabled_by_default_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.delenv("PG_LOG_DIR", raising=False)
    TestClient(create_app(Engine(None, SessionStore()))).post("/anonymize", json={"text": f"PESEL {PESEL}"})
    assert list(tmp_path.iterdir()) == []


def test_anonymize_logs_received_and_returned_with_timestamp(tmp_path):
    client(tmp_path).post("/anonymize", json={"text": f"PESEL {PESEL}"})
    e = lines(tmp_path)[0]
    assert e["ts"].startswith("2026-12-24T12:30") and e["endpoint"] == "/anonymize" and e["status"] == 200
    assert e["received"] == f"PESEL {PESEL}" and e["masked"] == "PESEL PESEL_001" and e["report"] == {"PESEL": 1}


def test_gateway_logs_all_four_stages_and_no_api_key(tmp_path):
    c = client(tmp_path, upstream=reply("Odpowiedź dla PESEL_001"))
    r = c.post("/v1/chat/completions", json={"model": "m", "messages": [{"role": "user", "content": f"PESEL {PESEL}"}]},
               headers={"Authorization": "Bearer sk-ant-SEKRETNY-KLUCZ-123"})
    assert r.status_code == 200
    e = lines(tmp_path)[0]
    assert e["endpoint"] == "/v1/chat/completions" and e["status"] == 200
    assert PESEL in json.dumps(e["received"]) and PESEL not in json.dumps(e["sent_upstream"])
    assert "PESEL_001" in json.dumps(e["sent_upstream"]) and "PESEL_001" in json.dumps(e["upstream_reply"])
    assert PESEL in json.dumps(e["returned_restored"], ensure_ascii=False) and e["report"] == {"PESEL": 1}
    assert "sk-ant" not in (tmp_path / "20261224.log").read_text(encoding="utf-8")


def test_masked_mode_never_writes_originals(tmp_path):
    c = client(tmp_path, content="masked", upstream=reply("ok PESEL_001"))
    c.post("/v1/chat/completions", json={"model": "m", "messages": [{"role": "user", "content": f"PESEL {PESEL}"}]})
    c.post("/anonymize", json={"text": f"PESEL {PESEL}"})
    assert PESEL not in (tmp_path / "20261224.log").read_text(encoding="utf-8")


def test_upstream_failure_logged_as_502(tmp_path):
    c = client(tmp_path, upstream=lambda req: httpx.Response(500, text="x"))
    c.post("/v1/chat/completions", json={"model": "m", "messages": [{"role": "user", "content": "x"}]})
    e = lines(tmp_path)[0]
    assert e["status"] == 502 and e["error"] == "upstream_error"


def test_errors_on_other_endpoints_are_logged(tmp_path):
    client(tmp_path).post("/restore", json={"text": "OSOBA_001", "session_id": "nie-ma"})
    e = lines(tmp_path)[0]
    assert e["endpoint"] == "/restore" and e["status"] == 404 and e["error"] == "session_not_found"


def test_file_is_private_and_json_lines(tmp_path):
    c = client(tmp_path)
    c.post("/anonymize", json={"text": "a"})
    c.post("/anonymize", json={"text": "b"})
    f = tmp_path / "20261224.log"
    assert stat.S_IMODE(os.stat(f).st_mode) == 0o600 and len(lines(tmp_path)) == 2


def test_retention_removes_old_logs_only(tmp_path):
    (tmp_path / "20261101.log").write_text("x")
    (tmp_path / "20261220.log").write_text("x")
    (tmp_path / "notatka.txt").write_text("x")
    client(tmp_path, retention_days=30).post("/anonymize", json={"text": "a"})
    assert not (tmp_path / "20261101.log").exists() and (tmp_path / "20261220.log").exists() and (tmp_path / "notatka.txt").exists()


def test_new_day_new_file(tmp_path):
    t = [NOW]
    audit = AuditLog(tmp_path, clock=lambda: t[0])
    c = TestClient(create_app(Engine(None, SessionStore()), audit=audit))
    c.post("/anonymize", json={"text": "a"})
    t[0] = NOW + timedelta(days=1)
    c.post("/anonymize", json={"text": "b"})
    assert (tmp_path / "20261224.log").exists() and (tmp_path / "20261225.log").exists()


def test_unwritable_directory_fails_at_startup(tmp_path):
    ro = tmp_path / "ro"
    ro.mkdir()
    ro.chmod(0o500)
    try:
        with pytest.raises(OSError):
            AuditLog(ro / "logs")
    finally:
        ro.chmod(0o700)


def test_unknown_content_mode_rejected(tmp_path):
    with pytest.raises(ValueError):
        AuditLog(tmp_path, content="all")
