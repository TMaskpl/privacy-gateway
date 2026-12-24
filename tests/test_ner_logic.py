from pathlib import Path

import pytest

from privacy_gateway.detectors.ner import (
    NerDetector, NerUnavailable, drop_stoplisted, mask_syslog_prefix, normalize_spans, split_windows,
)
from privacy_gateway.types import Span


def sp(cat, a, b, src="ner"):
    return Span(cat, a, b, src)


def test_normalize_trims_and_merges_adjacent():
    text = "xx Jan Kowalski, ul. Długa 5"
    spans = [sp("OSOBA", 2, 6), sp("OSOBA", 6, 15), sp("ADRES", 16, 28)]
    out = normalize_spans(text, spans)
    assert [(s.category, s.text(text)) for s in out] == [("OSOBA", "Jan Kowalski"), ("ADRES", "ul. Długa 5")]


def test_normalize_does_not_merge_different_categories():
    text = "Anna Kowalska Gdańsk"
    out = normalize_spans(text, [sp("OSOBA", 0, 13), sp("ADRES", 14, 20)])
    assert len(out) == 2


def test_stoplist_drops_product_names_and_months():
    text = "Hermes i Proxmox oraz Dec"
    spans = [sp("OSOBA", 0, 6), sp("OSOBA", 9, 16), sp("OSOBA", 22, 25)]
    assert drop_stoplisted(text, spans) == []


def test_stoplist_trims_honorific_but_keeps_name():
    text = "Pani Katarzyno, dzień dobry"
    out = drop_stoplisted(text, [sp("OSOBA", 0, 14)])
    assert [s.text(text) for s in out] == ["Katarzyno"]


def test_stoplist_keeps_jan_as_first_name():
    text = "Jan Kowalski"
    assert [s.text(text) for s in drop_stoplisted(text, [sp("OSOBA", 0, 12)])] == ["Jan Kowalski"]
    assert [s.text(text) for s in drop_stoplisted("Jan", [sp("OSOBA", 0, 3)])] == ["Jan"]


def test_stoplist_custom_ignore():
    text = "Zbyszek"
    assert drop_stoplisted(text, [sp("OSOBA", 0, 7)], ignore={"Zbyszek"}) == []


def test_split_windows_overlap_covers_all_tokens():
    w = split_windows(1000, size=480, overlap=64)
    covered = set()
    for a, b in w:
        assert b - a <= 480
        covered |= set(range(a, b))
    assert covered == set(range(1000))
    for (a1, b1), (a2, b2) in zip(w, w[1:]):
        assert b1 - a2 == 64


def test_split_windows_short_text_single_window():
    assert split_windows(10) == [(0, 10)]
    assert split_windows(0) == []


def test_syslog_prefix_not_sent_to_ner():
    text = "Jan 24 04:50:01 node pvestatd: got timeout\nDec  5 06:00:11 node sshd: ok"
    masked = mask_syslog_prefix(text)
    assert len(masked) == len(text)
    assert masked.startswith(" " * 16) and "pvestatd" in masked and "Dec" not in masked


def test_ner_unavailable_when_model_missing(tmp_path: Path):
    with pytest.raises(NerUnavailable):
        NerDetector(tmp_path)
