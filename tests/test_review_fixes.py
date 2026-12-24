"""Regresje z przeglądu końcowego M1."""
import time

import pytest
from fastapi.testclient import TestClient

from privacy_gateway.api import create_app
from privacy_gateway.detectors.structured import detect_structured
from privacy_gateway.engine import Engine
from privacy_gateway.pseudonymize import Mapping, restore
from privacy_gateway.resolve import resolve
from privacy_gateway.sessions import SessionLimit, SessionStore
from privacy_gateway.types import Span


def found(text):
    return {(s.category, s.text(text)) for s in detect_structured(text)}


# I1: brak kwadratowej złożoności
@pytest.mark.parametrize("text", [
    "urodzony" + " " * 30000,
    "a" * 100000,
    "a@b.pl " * 14000,
    "1" * 50000,
    "PL" + "1 " * 30000,
])
def test_detection_is_roughly_linear_on_adversarial_input(text):
    t0 = time.perf_counter()
    resolve(detect_structured(text))
    assert time.perf_counter() - t0 < 1.5


def test_resolve_many_spans_fast():
    spans = [Span("OSOBA", i * 3, i * 3 + 2, "ner") for i in range(30000)]
    t0 = time.perf_counter()
    assert len(resolve(spans)) == 30000
    assert time.perf_counter() - t0 < 1.5


# I2: e-mail z polskimi znakami w całości
def test_email_with_polish_letters_whole():
    t = "Napisz do józef.świątek@poczta.pl dziś"
    assert ("EMAIL", "józef.świątek@poczta.pl") in found(t)


# I3: restore sklejonych tokenów
def test_restore_glued_tokens():
    m = Mapping()
    m.token_for("OSOBA", "Jan")
    m.token_for("TELEFON", "600")
    assert restore("OSOBA_001TELEFON_001", m) == "Jan600"
    m2 = Mapping()
    m2.token_for("OSOBA", "A")
    m2.token_for("OSOBA", "Kowalski")
    assert restore("autor: OSOBA_0022", m2) == "autor: Kowalski2"


# I4: błąd serwera nie rzuca dalej (uvicorn zalogowałby traceback z treścią)
def test_internal_error_is_not_reraised():
    class Exploding:
        ner_enabled = False
        max_chars = 1000

        def anonymize(self, text, session_id=None):
            raise ValueError(f"zły tekst: {text[:20]}")

    c = TestClient(create_app(Exploding()), raise_server_exceptions=True)
    r = c.post("/anonymize", json={"text": "Jan Kowalski PESEL 44051401359"})
    assert r.status_code == 500 and r.json() == {"detail": "internal_error"}


# I5: limit sesji
def test_session_limit_and_recovery():
    class Clock:
        t = 0.0

        def __call__(self):
            return self.t

    clock = Clock()
    s = SessionStore(ttl_s=10, max_sessions=2, clock=clock)
    s.create(), s.create()
    with pytest.raises(SessionLimit):
        s.create()
    clock.t = 11
    s.create()  # wygasłe zostały usunięte


def test_api_429_when_sessions_exhausted():
    c = TestClient(create_app(Engine(None, SessionStore(max_sessions=1))))
    assert c.post("/anonymize", json={"text": "x"}).status_code == 200
    r = c.post("/anonymize", json={"text": "x"})
    assert r.status_code == 429 and r.json() == {"detail": "too_many_sessions"}


def test_from_env_reads_max_sessions():
    e = Engine.from_env({"PG_NER": "off", "PG_MAX_SESSIONS": "1"})
    e.anonymize("x")
    with pytest.raises(SessionLimit):
        e.anonymize("y")


# M1 -> Important: typowe zapisy, które przechodziły jawnie
@pytest.mark.parametrize("cat,val", [
    ("IBAN", "pl61 1090 1014 0000 0712 1981 2874"),
    ("IBAN", "PL61-1090-1014-0000-0712-1981-2874"),
    ("NIP", "526 025 02 74"),
    ("TELEFON", "600.100.200"),
    ("TELEFON", "600 10 02 00"),
])
def test_common_notations_detected(cat, val):
    assert (cat, val) in found(f"dane: {val} koniec")


def test_dotted_phone_does_not_match_inside_ip():
    assert not [c for c, _ in found("połączenie z 192.168.100.200 port 22") if c == "TELEFON"]
