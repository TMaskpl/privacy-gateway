import json
import logging

import httpx
from fastapi.testclient import TestClient

from privacy_gateway.api import create_app
from privacy_gateway.detectors.ner import NerUnavailable
from privacy_gateway.engine import Engine
from privacy_gateway.sessions import SessionStore

UP = "https://upstream.example"


def make(handler, engine=None, upstream=UP):
    engine = engine or Engine(None, SessionStore())
    factory = lambda: httpx.Client(transport=httpx.MockTransport(handler))  # noqa: E731
    return TestClient(create_app(engine, upstream_url=upstream, http_client_factory=factory), raise_server_exceptions=False)


def ok_reply(content, calls=None):
    def handler(request: httpx.Request):
        if calls is not None:
            calls.append(json.loads(request.content))
            calls.append(dict(request.headers))
        return httpx.Response(200, json={"id": "x", "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
                                         "usage": {"total_tokens": 5}})
    return handler


def chat(c, messages, **extra):
    return c.post("/v1/chat/completions", json={"model": "m", "messages": messages, **extra},
                  headers={"Authorization": "Bearer sk-test-123"})


def test_forwards_anonymized_messages_and_restores_reply():
    calls = []
    c = make(ok_reply("Wysłałem wiadomość do PESEL_001 oraz tel. TELEFON_001", calls))
    r = chat(c, [{"role": "user", "content": "Napisz maila, PESEL 44051401359, tel. 600-100-200"}])
    assert r.status_code == 200
    assert "44051401359" not in json.dumps(calls[0]) and "PESEL_001" in calls[0]["messages"][0]["content"]
    assert r.json()["choices"][0]["message"]["content"] == "Wysłałem wiadomość do 44051401359 oraz tel. 600-100-200"
    assert r.json()["usage"] == {"total_tokens": 5}


def test_multipart_text_parts_anonymized():
    calls = []
    c = make(ok_reply("ok", calls))
    chat(c, [{"role": "user", "content": [{"type": "text", "text": "tel 600-100-200"}, {"type": "text", "text": "mail jan@firma.pl"}]}])
    parts = calls[0]["messages"][0]["content"]
    assert [p["text"] for p in parts] == ["tel TELEFON_001", "mail EMAIL_001"] and parts[0]["type"] == "text"


def test_authorization_forwarded_not_logged(caplog):
    caplog.set_level(logging.DEBUG)
    calls = []
    chat(make(ok_reply("ok", calls)), [{"role": "user", "content": "x"}])
    assert calls[1]["authorization"] == "Bearer sk-test-123"
    assert "sk-test-123" not in caplog.text


def test_stream_rejected():
    r = chat(make(ok_reply("x")), [{"role": "user", "content": "x"}], stream=True)
    assert r.status_code == 400 and r.json() == {"detail": "stream_not_supported"}


def test_not_configured_503():
    r = chat(make(ok_reply("x"), upstream=""), [{"role": "user", "content": "x"}])
    assert r.status_code == 503 and r.json() == {"detail": "gateway_not_configured"}


def test_upstream_error_502_without_text():
    def boom(request):
        return httpx.Response(500, text="błąd: " + request.content.decode())
    r = chat(make(boom), [{"role": "user", "content": "PESEL 44051401359"}])
    assert r.status_code == 502 and r.json() == {"detail": "upstream_error"} and "PESEL" not in r.text


def test_upstream_network_error_502():
    def down(request):
        raise httpx.ConnectError("nie można połączyć")
    r = chat(make(down), [{"role": "user", "content": "x"}])
    assert r.status_code == 502 and r.json() == {"detail": "upstream_error"}


def test_ner_unavailable_nothing_sent():
    class Broken:
        def detect(self, text):
            raise NerUnavailable("boom")

    calls = []
    r = chat(make(ok_reply("x", calls), Engine(Broken(), SessionStore())), [{"role": "user", "content": "Jan Kowalski"}])
    assert r.status_code == 503 and calls == []


def test_all_roles_and_consistent_tokens_across_messages():
    calls = []
    c = make(ok_reply("ok", calls))
    chat(c, [{"role": "system", "content": "Klient PESEL 44051401359"}, {"role": "user", "content": "powtórzę 44051401359"},
             {"role": "assistant", "content": "tak, 44051401359"}])
    contents = [m["content"] for m in calls[0]["messages"]]
    assert contents == ["Klient PESEL PESEL_001", "powtórzę PESEL_001", "tak, PESEL_001"]


def test_tool_call_arguments_name_and_user_anonymized():
    calls = []
    c = make(ok_reply("ok", calls))
    chat(c, [{"role": "assistant", "content": None, "name": "jan@firma.pl", "tool_calls": [
        {"id": "call_1", "type": "function", "function": {"name": "lookup", "arguments": '{"pesel": "44051401359"}'}}]}],
         user="anna@firma.pl")
    m = calls[0]["messages"][0]
    assert "44051401359" not in m["tool_calls"][0]["function"]["arguments"]
    assert m["tool_calls"][0]["id"] == "call_1" and m["role"] == "assistant" and m["content"] is None
    assert m["name"] == "EMAIL_001" and calls[0]["user"] == "EMAIL_002"


def test_invalid_body_422_no_echo():
    c = make(ok_reply("x"))
    r = c.post("/v1/chat/completions", json={"model": "m", "messages": "SEKRET"})
    assert r.status_code == 422 and "SEKRET" not in r.text
