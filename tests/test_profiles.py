from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from privacy_gateway.api import create_app
from privacy_gateway.detectors.structured import detect_structured
from privacy_gateway.engine import Engine
from privacy_gateway.sessions import SessionStore
from privacy_gateway.stoplist import Dictionary

LOG = (Path(__file__).parent / "fixtures" / "proxmox.log").read_text(encoding="utf-8")


def eng(profile, **kw):
    return Engine(ner=None, store=SessionStore(), profile=profile, **kw)


def test_logs_profile_masks_ip_mac_host_secret():
    r = eng("logs").anonymize("Dec 24 04:51:12 srv-app01 x: 10.10.53.77 bc:24:11:76:64:33 password=Tajne123")
    for secret in ("srv-app01", "10.10.53.77", "bc:24:11:76:64:33", "Tajne123"):
        assert secret not in r.text
    assert {"HOST", "IP", "MAC", "SEKRET"} <= set(r.report)


def test_docs_profile_leaves_ips():
    assert eng("docs").anonymize("serwer 10.254.0.1 działa").text == "serwer 10.254.0.1 działa"


def test_logs_profile_pid_not_phone_but_formatted_phone_is():
    text = "pid 123456789 oraz tel. +48 600 100 200 i 600-100-200"
    assert "TELEFON" not in {s.category for s in detect_structured("pid 123456789", strict_phone=True)}
    r = eng("logs").anonymize(text)
    assert r.text.startswith("pid 123456789") and r.report == {"TELEFON": 2}
    assert eng("docs").anonymize("pid 123456789").report == {"TELEFON": 1}


def test_logs_profile_still_masks_pesel():
    assert eng("logs").anonymize("PESEL 44051401359").text == "PESEL PESEL_001"


def test_invalid_profile_fails_fast():
    with pytest.raises(ValueError, match="invalid_profile"):
        eng("nieznany")
    with pytest.raises(ValueError, match="invalid_profile"):
        Engine.from_env({"PG_NER": "off", "PG_PROFILE": "x"})


def test_from_env_profile_default_and_logs():
    assert Engine.from_env({"PG_NER": "off"}).profile == "docs"
    assert Engine.from_env({"PG_NER": "off", "PG_PROFILE": "logs"}).profile == "logs"


def test_health_reports_profile():
    c = TestClient(create_app(eng("logs")))
    assert c.get("/health").json() == {"status": "ok", "ner": "off", "profile": "logs", "verifier": "off"}


def test_logs_roundtrip_consistent_tokens():
    e = eng("logs")
    text = "\n".join(f"conn from 10.0.0.5 try {i}" for i in range(100))
    r = e.anonymize(text)
    assert r.text.count("IP_001") == 100 and "IP_002" not in r.text
    assert e.restore(r.text, r.session_id) == text


def test_dictionary_applies_in_docs_profile_too():
    d = Dictionary(frozenset(), frozenset({"srv-db01"}), frozenset({"ProjektOrion"}))
    r = eng("docs", dictionary=d).anonymize("srv-db01 uruchomił ProjektOrion")
    assert r.text == "HOST_001 uruchomił NAZWA_001"


def test_proxmox_fixture_acceptance():
    e = eng("logs")
    r = e.anonymize(LOG)
    for secret in ("srv-app01", "10.10.53.77", "bc:24:11:76:64:33", "203.0.113.9", "jkowalski", "anowak", "abcdef0123456789abcdef",
                   "pbs.firma.pl", "jan.nowak@firma.pl", "10.254.0.1"):
        assert secret not in r.text, secret
    assert "Accepted publickey for root" in r.text and "pid 123456789" in r.text and "got timeout" in r.text
    assert e.restore(r.text, r.session_id) == LOG
