"""Regresje z przeglądu końcowego M2–M4."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from privacy_gateway.api import create_app
from privacy_gateway.detectors.logs import detect_logs
from privacy_gateway.engine import Engine
from privacy_gateway.sessions import SessionStore
from test_gateway import chat, make, ok_reply

MSG = [{"role": "user", "content": "x"}]


def sent(**extra):
    calls = []
    c = make(ok_reply("ok", calls))
    r = chat(c, MSG, **extra)
    return r, calls


# C1: pola najwyższego poziomu
def test_top_level_text_fields_are_anonymized():
    r, calls = sent(
        metadata={"k": "PESEL 44051401359"},
        tools=[{"type": "function", "function": {"name": "lookup", "description": "dla jan@firma.pl",
                                                 "parameters": {"type": "object", "properties": {"x": {"description": "IP 10.1.2.3"}}}}}],
        prediction={"type": "content", "content": "dokument z 44051401359"},
        stop=["PESEL 44051401359"],
        response_format={"type": "json_schema", "json_schema": {"name": "s", "schema": {"description": "tel. 600-100-200"}}},
        temperature=0.2)
    assert r.status_code == 200
    body = json.dumps(calls[0])
    for secret in ("44051401359", "jan@firma.pl", "600-100-200"):
        assert secret not in body, secret
    assert calls[0]["temperature"] == 0.2 and calls[0]["tools"][0]["function"]["name"] == "lookup"


def test_unknown_top_level_field_rejected_and_nothing_sent():
    r, calls = sent(prompt="PESEL 44051401359", custom_field="x")
    assert r.status_code == 400 and r.json() == {"detail": "unsupported_field"} and calls == []


# C2: sesje nie zostają w pamięci
def test_gateway_discards_session_even_on_upstream_error():
    store = SessionStore()
    c = make(lambda req: httpx.Response(500, text="x"), Engine(None, store))
    chat(c, MSG)
    assert len(store) == 0
    chat(make(ok_reply("ok"), Engine(None, store)), MSG)
    assert len(store) == 0


def test_gateway_survives_many_requests_with_small_session_limit():
    c = make(ok_reply("ok"), Engine(None, SessionStore(max_sessions=2)))
    assert all(chat(c, MSG).status_code == 200 for _ in range(10))


def test_preview_does_not_retain_session():
    store = SessionStore()
    c = TestClient(create_app(Engine(None, store)))
    r = c.post("/preview", json={"text": "PESEL 44051401359"})
    assert r.status_code == 200 and "session_id" not in r.json() and len(store) == 0


# C3: sekrety w typowych zapisach
@pytest.mark.parametrize("text,value", [
    ("DB_PASSWORD=abcdef", "abcdef"), ("MYSQL_ROOT_PASSWORD=Tajne1", "Tajne1"), ("secret_key=abc123", "abc123"),
    ("client_secret=zzzz1", "zzzz1"), ("access_token=tok123", "tok123"), ("auth_token: tok456", "tok456"),
    ("authToken=abcdef", "abcdef"), ('password: "x y z"', "x y z"), ("--password abcdef", "abcdef"),
    ("Authorization: Token abcdef123", "abcdef123"), ("key sk-proj-AbCdEfGhIjKlMnOpQrStUvWx", "sk-proj-AbCdEfGhIjKlMnOpQrStUvWx"),
    ("k AIzaSyA1234567890abcdefghijklmnopqrstuv", "AIzaSyA1234567890abcdefghijklmnopqrstuv"),
    ('{"token": "abc"}', "abc"), ("pwd='a b'", "a b"),
])
def test_secret_formats(text, value):
    assert ("SEKRET", value) in {(s.category, s.text(text)) for s in detect_logs(text)}


# I1: IPv4 osadzony w IPv6
@pytest.mark.parametrize("text,whole", [("addr ::ffff:10.1.2.3 ok", "::ffff:10.1.2.3"), ("fe80::1.2.3.4 x", "fe80::1.2.3.4")])
def test_ipv4_embedded_in_ipv6_fully_masked(text, whole):
    e = Engine(None, SessionStore(), profile="logs")
    out = e.anonymize(text).text
    assert "1.2.3" not in out and "10.1.2" not in out and "." not in out.replace("ok", "")


# I2: offsety API w punktach kodowych (kontrakt dla klienta JS)
def test_preview_offsets_are_code_points():
    c = TestClient(create_app(Engine(None, SessionStore())))
    text = "😀😀 mail jan@firma.pl"
    s = c.post("/preview", json={"text": text}).json()["spans"][0]
    assert list(text)[s["start"]:s["end"]] == list("jan@firma.pl")


# I3: treści binarne i pola techniczne
@pytest.mark.parametrize("part", [
    {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
    {"type": "input_audio", "input_audio": {"data": "AAAA", "format": "wav"}},
    {"type": "file", "file": {"file_data": "AAAA", "filename": "jan.pdf"}},
])
def test_binary_parts_rejected_by_default(part):
    calls = []
    c = make(ok_reply("ok", calls))
    r = chat(c, [{"role": "user", "content": [{"type": "text", "text": "hej"}, part]}])
    assert r.status_code == 400 and r.json() == {"detail": "binary_content_not_supported"} and calls == []


def test_binary_parts_allowed_with_flag():
    calls = []
    factory = lambda: httpx.Client(transport=httpx.MockTransport(ok_reply("ok", calls)))  # noqa: E731
    c = TestClient(create_app(Engine(None, SessionStore()), upstream_url="https://u.example", http_client_factory=factory,
                              allow_binary=True))
    img = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
    assert chat(c, [{"role": "user", "content": [img]}]).status_code == 200
    assert calls[0]["messages"][0]["content"] == [img]


def test_technical_keys_are_not_blindly_skipped():
    calls = []
    c = make(ok_reply("ok", calls))
    chat(c, [{"role": "user", "id": "jan@firma.pl", "content": "x", "meta": {"anna@firma.pl": "v"}}])
    m = json.dumps(calls[0]["messages"][0])
    assert "jan@firma.pl" not in m and "anna@firma.pl" not in m and calls[0]["messages"][0]["role"] == "user"


def test_deep_nesting_rejected_400():
    deep = cur = {}
    for _ in range(200):
        cur["a"] = {}
        cur = cur["a"]
    r = chat(make(ok_reply("ok")), [{"role": "user", "content": "x", "meta": deep}])
    assert r.status_code == 400 and r.json() == {"detail": "too_deep"}


# I4: limit rozmiaru
def test_chunked_body_over_limit_rejected():
    c = TestClient(create_app(Engine(None, SessionStore(), max_chars=1000)), raise_server_exceptions=False)
    r = c.post("/anonymize", content=iter([b'{"text": "' + b"x" * 50000, b'"}']), headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json() == {"detail": "input_too_large"}


def test_gateway_total_size_limited():
    c = make(ok_reply("ok"), Engine(None, SessionStore(), max_chars=100))
    r = chat(c, [{"role": "user", "content": "a" * 60}, {"role": "user", "content": "b" * 60}])
    assert r.status_code == 413


# 3xx z upstream
def test_upstream_redirect_is_error():
    def redirect(request):
        return httpx.Response(302, json={"choices": [{"message": {"content": "x"}}]})
    r = chat(make(redirect), MSG)
    assert r.status_code == 502


# I5: podgląd
def test_preview_page_requires_ack_and_resets_on_edit():
    html = TestClient(create_app(Engine(None, SessionStore()))).get("/").text
    assert 'id="ack"' in html
    assert 'addEventListener("input"' in html
    assert "isSecureContext" in html
    assert "Array.from(" in html
