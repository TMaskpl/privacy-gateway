from __future__ import annotations

import os
from collections import Counter
from collections.abc import Mapping as MappingABC
from dataclasses import dataclass
from pathlib import Path

from privacy_gateway.detectors.ner import NerDetector, NerUnavailable
from privacy_gateway.detectors.logs import detect_dictionary, detect_logs
from privacy_gateway.detectors.structured import detect_structured
from privacy_gateway.pseudonymize import pseudonymize, restore
from privacy_gateway.resolve import resolve
from privacy_gateway.verifier import Verifier
from privacy_gateway.sessions import SessionStore
from privacy_gateway.stoplist import Dictionary, load_dictionary
from privacy_gateway.types import Span

__all__ = ["Engine", "InputTooLarge", "NerUnavailable", "Result"]


class InputTooLarge(ValueError):
    """Tekst przekracza PG_MAX_CHARS. Komunikat nie zawiera treści."""


@dataclass
class Result:
    text: str
    session_id: str
    report: dict[str, int]


class Engine:
    PROFILES = ("docs", "logs")

    def __init__(self, ner: NerDetector | None, store: SessionStore, max_chars: int = 200_000,
                 profile: str = "docs", dictionary: Dictionary | None = None, min_score: float = 0.9,
                 verifier: "Verifier | None" = None) -> None:
        if profile not in self.PROFILES:
            raise ValueError("invalid_profile")
        self._ner = ner
        self._store = store
        self._max = max_chars
        self.profile = profile
        self.min_score = min_score
        self._dict = dictionary or Dictionary()
        self._verifier = verifier

    @property
    def max_chars(self) -> int:
        return self._max

    @property
    def verifier_enabled(self) -> bool:
        return self._verifier is not None

    @property
    def ner_enabled(self) -> bool:
        return self._ner is not None

    def verify(self, text: str) -> list[dict[str, str]]:
        """Drugi model czyta tekst po anonimizacji; puste, gdy weryfikator wyłączony."""
        return self._verifier.verify(text) if self._verifier else []

    def detect(self, text: str) -> list[Span]:
        """Rozstrzygnięte trafienia (reguły + NER) bez zamiany tekstu i bez sesji."""
        logs = self.profile == "logs"
        spans = detect_structured(text, strict_phone=logs)
        spans += detect_logs(text, self._dict) if logs else detect_dictionary(text, self._dict)
        if self._ner is not None:
            spans += self._ner.detect(text)  # NerUnavailable propaguje się: fail-closed
        return resolve(spans)

    def anonymize(self, text: str, session_id: str | None = None) -> Result:
        return self.anonymize_detailed(text, session_id)[0]

    def anonymize_detailed(self, text: str, session_id: str | None = None) -> tuple[Result, list[dict]]:
        """Jak `anonymize`, plus opis trafień dla podglądu (offsety w oryginale, token, niepewność)."""
        if len(text) > self._max:
            raise InputTooLarge("input_too_large")
        sid = session_id if session_id is not None else self._store.create()
        mapping = self._store.get(sid)
        resolved = self.detect(text)
        out = pseudonymize(text, resolved, mapping)
        hits = [{"category": s.category, "start": s.start, "end": s.end, "score": round(s.score, 4),
                 "uncertain": s.source == "ner" and s.score < self.min_score,
                 "token": mapping.token_for(s.category, text[s.start:s.end])} for s in resolved]
        return Result(out, sid, dict(Counter(s.category for s in resolved))), hits

    def discard(self, session_id: str) -> None:
        """Usuwa sesję (mapowanie z oryginałami) z pamięci."""
        self._store.delete(session_id)

    def restore(self, text: str, session_id: str) -> str:
        return restore(text, self._store.get(session_id))

    @classmethod
    def from_env(cls, env: MappingABC[str, str] | None = None) -> "Engine":
        env = os.environ if env is None else env
        ner: NerDetector | None = None
        dictionary = load_dictionary(env.get("PG_DICTIONARY"))
        profile = env.get("PG_PROFILE", "docs")
        if profile not in cls.PROFILES:
            raise ValueError("invalid_profile")
        if env.get("PG_NER", "on").lower() != "off":
            ner = NerDetector(Path(env.get("PG_MODEL_DIR", "models/herbert-pii")), dictionary.ignore)
        verifier = None
        if env.get("PG_VERIFIER", "off").lower() == "on":
            verifier = Verifier(Path(env.get("PG_VERIFIER_DIR", "models/piitier")), dictionary.ignore)
        store = SessionStore(ttl_s=int(env.get("PG_TTL", "3600")), max_sessions=int(env.get("PG_MAX_SESSIONS", "1000")))
        return cls(ner, store, int(env.get("PG_MAX_CHARS", "200000")), profile, dictionary,
                   float(env.get("PG_MIN_SCORE", "0.9")), verifier)
