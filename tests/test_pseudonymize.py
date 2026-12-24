from privacy_gateway.pseudonymize import Mapping, pseudonymize, restore
from privacy_gateway.types import Span


def spans_for(text, *pairs):
    return [Span(cat, text.index(val), text.index(val) + len(val), "rules") for cat, val in pairs]


def test_same_value_same_token():
    m = Mapping()
    assert m.token_for("OSOBA", "Jan Kowalski") == m.token_for("OSOBA", "Jan Kowalski") == "OSOBA_001"


def test_numbering_per_category():
    m = Mapping()
    assert m.token_for("OSOBA", "A") == "OSOBA_001"
    assert m.token_for("OSOBA", "B") == "OSOBA_002"
    assert m.token_for("PESEL", "44051401359") == "PESEL_001"


def test_restore_roundtrip():
    text = "Jan Kowalski (PESEL 44051401359) mieszka w Katowicach. Jan Kowalski prosi o kontakt."
    j = text.rindex("Jan Kowalski")
    spans = [Span("OSOBA", 0, 12, "ner"), Span("PESEL", text.index("44051401359"), text.index("44051401359") + 11, "rules"),
             Span("OSOBA", j, j + 12, "ner")]
    m = Mapping()
    out = pseudonymize(text, spans, m)
    assert out == "OSOBA_001 (PESEL PESEL_001) mieszka w Katowicach. OSOBA_001 prosi o kontakt."
    assert restore(out, m) == text


def test_restore_ignores_unknown_token_like_text():
    m = Mapping()
    m.token_for("OSOBA", "Jan")
    assert restore("OSOBA_001 i OSOBA_099 oraz FOO_123", m) == "Jan i OSOBA_099 oraz FOO_123"


def test_restore_longest_token_first_no_partial_replace():
    m = Mapping()
    for i in range(12):
        m.token_for("OSOBA", f"osoba{i}")
    assert restore("OSOBA_010 OSOBA_001", m) == "osoba9 osoba0"


def test_token_collision_in_input():
    text = "Notatka OSOBA_001 dotyczy Jana Kowalskiego"
    spans = spans_for(text, ("OSOBA", "Jana Kowalskiego"))
    m = Mapping()
    out = pseudonymize(text, spans, m)
    assert "OSOBA_001 dotyczy OSOBA_002" in out
    assert restore(out, m) == text


def test_reuse_of_issued_token_in_same_session_restores():
    m = Mapping()
    first = pseudonymize("Jan Kowalski", [Span("OSOBA", 0, 12, "ner")], m)
    assert first == "OSOBA_001"
    t2 = "Pisał OSOBA_001 oraz Anna Nowak"
    a = t2.index("Anna")
    second = pseudonymize(t2, [Span("OSOBA", a, a + 10, "ner")], m)
    assert second == "Pisał OSOBA_001 oraz OSOBA_002"
    assert restore(second, m) == "Pisał Jan Kowalski oraz Anna Nowak"


def test_pseudonymize_without_spans_returns_text():
    assert pseudonymize("nic tu nie ma", [], Mapping()) == "nic tu nie ma"
