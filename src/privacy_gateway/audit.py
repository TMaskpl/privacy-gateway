"""Opcjonalny dziennik audytowy: co przyszło, co poszło do modelu zewnętrznego i co wróciło (JSON lines, plik na dzień).

Domyślnie wyłączony (PG_LOG_DIR). Tryb `full` zapisuje także oryginały (dane osobowe!), tryb `masked` tylko postać
zanonimizowaną. Plik ma prawa 0600, stare pliki są usuwane po PG_LOG_RETENTION_DAYS. Nigdy nie zapisujemy nagłówków (klucz API).
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

log = logging.getLogger("privacy_gateway")
ORIGINAL_KEYS = ("received", "returned_restored")  # pola z danymi sprzed anonimizacji lub po odtworzeniu
_FILE = re.compile(r"^(\d{8})\.log$")


class AuditLog:
    def __init__(self, directory: str | Path, content: str = "full", retention_days: int = 30,
                 clock: Callable[[], datetime] | None = None, tz: str = "UTC") -> None:
        if content not in ("full", "masked"):
            raise ValueError("PG_LOG_CONTENT musi być 'full' lub 'masked'")
        self.dir = Path(directory)
        self.content = content
        self.retention_days = retention_days
        self._clock = clock or (lambda: datetime.now(ZoneInfo(tz)))
        self._lock = threading.Lock()
        self._purged_for: str | None = None
        self.dir.mkdir(parents=True, exist_ok=True)
        probe = self.dir / ".write-test"
        probe.write_text("ok")  # błąd = kontener nie wstaje (nie udajemy, że audyt działa)
        probe.unlink()

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> AuditLog | None:
        env = os.environ if env is None else env
        d = env.get("PG_LOG_DIR", "").strip()
        if not d:
            return None
        return cls(d, env.get("PG_LOG_CONTENT", "full"), int(env.get("PG_LOG_RETENTION_DAYS", "30")), tz=env.get("TZ") or "UTC")

    def write(self, event: dict) -> None:
        now = self._clock()
        if self.content == "masked":
            event = {k: v for k, v in event.items() if k not in ORIGINAL_KEYS}
        entry = {"ts": now.isoformat(timespec="milliseconds"), **event}
        day = now.strftime("%Y%m%d")
        try:
            with self._lock:
                if self._purged_for != day:
                    self._purge(now)
                    self._purged_for = day
                fd = os.open(self.dir / f"{day}.log", os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as exc:  # nie przerywamy obsługi żądania, ale głośno sygnalizujemy (bez treści)
            log.error("audit_write_failed %s", type(exc).__name__)

    def _purge(self, now: datetime) -> None:
        limit = (now - timedelta(days=self.retention_days)).strftime("%Y%m%d")
        for p in self.dir.iterdir():
            m = _FILE.match(p.name)
            if m and m.group(1) < limit:
                p.unlink(missing_ok=True)
