from __future__ import annotations

import secrets
import time
from collections.abc import Callable

from privacy_gateway.pseudonymize import Mapping


class SessionNotFound(KeyError):
    """Sesja nie istnieje lub wygasła."""


class SessionLimit(RuntimeError):
    """Osiągnięto maksymalną liczbę równoczesnych sesji."""


class SessionStore:
    """Sesje tylko w RAM; TTL liczony od ostatniego użycia."""

    def __init__(self, ttl_s: int = 3600, clock: Callable[[], float] = time.monotonic,
                 max_sessions: int = 1000) -> None:
        self._ttl = ttl_s
        self._max = max_sessions
        self._clock = clock
        self._data: dict[str, tuple[Mapping, float]] = {}

    def __len__(self) -> int:
        return len(self._data)

    def create(self) -> str:
        self.purge_expired()
        if len(self._data) >= self._max:
            raise SessionLimit("too_many_sessions")
        sid = secrets.token_urlsafe(16)
        self._data[sid] = (Mapping(), self._clock() + self._ttl)
        return sid

    def get(self, session_id: str) -> Mapping:
        entry = self._data.get(session_id)
        if entry is None or entry[1] < self._clock():
            self._data.pop(session_id, None)
            raise SessionNotFound("session_not_found")
        mapping = entry[0]
        self._data[session_id] = (mapping, self._clock() + self._ttl)
        return mapping

    def delete(self, session_id: str) -> None:
        self._data.pop(session_id, None)

    def purge_expired(self) -> None:
        now = self._clock()
        for sid in [k for k, (_, exp) in self._data.items() if exp < now]:
            del self._data[sid]
