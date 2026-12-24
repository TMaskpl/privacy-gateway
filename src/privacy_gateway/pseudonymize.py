from __future__ import annotations

import re
from collections.abc import Iterable

from privacy_gateway.types import Span

_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Z]+_\d{3,}(?![A-Za-z0-9_])")


class Mapping:
    """Mapowanie wartość <-> token w obrębie jednej sesji. Tylko w pamięci."""

    def __init__(self) -> None:
        self._by_value: dict[tuple[str, str], str] = {}
        self._by_token: dict[str, str] = {}
        self._counters: dict[str, int] = {}
        self._reserved: set[str] = set()

    def reserve(self, tokens: Iterable[str]) -> None:
        """Tokeny, które wystąpiły w tekście wejściowym jako zwykły tekst: nie wolno ich nadawać."""
        self._reserved |= {t for t in tokens if t not in self._by_token}

    def token_for(self, category: str, value: str) -> str:
        key = (category, value)
        if key in self._by_value:
            return self._by_value[key]
        n = self._counters.get(category, 0)
        while True:
            n += 1
            token = f"{category}_{n:03d}"
            if token not in self._reserved:
                break
        self._counters[category] = n
        self._by_value[key] = token
        self._by_token[token] = value
        return token

    def items(self) -> dict[str, str]:
        return dict(self._by_token)

    @classmethod
    def from_items(cls, items: dict[str, str]) -> "Mapping":
        """Odtwarza mapowanie zapisane przez CLI (token -> oryginał)."""
        m = cls()
        for token, value in items.items():
            category, _, num = token.rpartition("_")
            m._by_token[token] = value
            m._by_value[(category, value)] = token
            m._counters[category] = max(m._counters.get(category, 0), int(num))
        return m


def pseudonymize(text: str, spans: list[Span], mapping: Mapping) -> str:
    """`spans` muszą być rozstrzygnięte (bez nakładek)."""
    mapping.reserve(_TOKEN_RE.findall(text))
    out: list[str] = []
    pos = 0
    for s in sorted(spans, key=lambda x: x.start):
        out.append(text[pos:s.start])
        out.append(mapping.token_for(s.category, text[s.start:s.end]))
        pos = s.end
    out.append(text[pos:])
    return "".join(out)


def restore(text: str, mapping: Mapping) -> str:
    """Jednoprzebiegowo; zamienia wyłącznie tokeny znane z mapowania."""
    known = mapping.items()
    if not known:
        return text
    # tylko znane tokeny, najdłuższe pierwsze, bez wymogu granic słowa: radzi sobie z tokenem sklejonym z tekstem
    pattern = re.compile("|".join(re.escape(t) for t in sorted(known, key=len, reverse=True)))
    return pattern.sub(lambda m: known[m.group(0)], text)
