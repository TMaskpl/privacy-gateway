from __future__ import annotations

from privacy_gateway.intervals import IntervalSet
from privacy_gateway.types import Span


def resolve(spans: list[Span]) -> list[Span]:
    """Usuwa nakładki: reguły wygrywają z NER, potem dłuższy span; wynik posortowany po `start`."""
    ranked = sorted(spans, key=lambda s: (s.source != "rules", -(s.end - s.start), s.start))
    accepted: list[Span] = []
    taken = IntervalSet()
    for s in ranked:
        if not taken.overlaps(s.start, s.end):
            taken.add(s.start, s.end)
            accepted.append(s)
    return sorted(accepted, key=lambda s: s.start)
