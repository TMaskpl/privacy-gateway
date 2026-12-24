import pytest

from privacy_gateway.sessions import SessionNotFound, SessionStore


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_session_roundtrip_keeps_mapping():
    store = SessionStore(ttl_s=60, clock=Clock())
    sid = store.create()
    store.get(sid).token_for("OSOBA", "Jan")
    assert store.get(sid).items() == {"OSOBA_001": "Jan"}
    assert len(sid) >= 16


def test_session_expires():
    clock = Clock()
    store = SessionStore(ttl_s=60, clock=clock)
    sid = store.create()
    clock.t = 61
    with pytest.raises(SessionNotFound):
        store.get(sid)


def test_session_ttl_refreshed_on_use():
    clock = Clock()
    store = SessionStore(ttl_s=60, clock=clock)
    sid = store.create()
    clock.t = 50
    store.get(sid)
    clock.t = 100
    store.get(sid)  # nie wygasła, bo użycie odświeża TTL


def test_session_not_found():
    with pytest.raises(SessionNotFound):
        SessionStore().get("nie-ma")


def test_purge_expired_removes_sessions():
    clock = Clock()
    store = SessionStore(ttl_s=10, clock=clock)
    store.create()
    clock.t = 11
    store.purge_expired()
    assert len(store) == 0
