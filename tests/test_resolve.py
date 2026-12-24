from privacy_gateway.resolve import resolve
from privacy_gateway.types import Span


def test_rules_beat_ner_on_overlap():
    ner = Span("OSOBA", 0, 20, "ner")
    rule = Span("PESEL", 5, 16, "rules")
    assert resolve([ner, rule]) == [rule]


def test_longer_span_wins_between_same_source():
    short = Span("OSOBA", 0, 5, "ner")
    long = Span("ADRES", 3, 20, "ner")
    assert resolve([short, long]) == [long]


def test_non_overlapping_kept_and_sorted():
    a, b = Span("OSOBA", 10, 15, "ner"), Span("PESEL", 0, 5, "rules")
    assert resolve([a, b]) == [b, a]


def test_adjacent_spans_are_not_overlapping():
    a, b = Span("OSOBA", 0, 5, "ner"), Span("ADRES", 5, 9, "ner")
    assert resolve([a, b]) == [a, b]


def test_empty():
    assert resolve([]) == []
