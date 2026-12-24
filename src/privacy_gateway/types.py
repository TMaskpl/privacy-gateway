from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Span:
    """Fragment tekstu uznany za dane wrażliwe. Offsety w znakach, [start, end)."""

    category: str
    start: int
    end: int
    source: str
    score: float = 1.0

    def text(self, s: str) -> str:
        return s[self.start : self.end]
