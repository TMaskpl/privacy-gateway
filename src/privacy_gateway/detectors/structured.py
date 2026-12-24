"""Detektory pewne: regex + sumy kontrolne. Zwracają Span(source="rules")."""

from __future__ import annotations

import re

from privacy_gateway import validators as v
from privacy_gateway.intervals import IntervalSet
from privacy_gateway.types import Span

_SRC = "rules"


def _strip(s: str) -> str:
    return re.sub(r"[ -]", "", s)


# (kategoria, regex, grupa, walidator(tekst_bez_separatorów) lub None). Kolejność = priorytet.
_RULES: list[tuple[str, re.Pattern[str], int, object]] = [
    ("IBAN", re.compile(r"(?<![\w])(?:(?i:PL)[ -]?)?\d{2}(?:[ -]?\d{4}){6}(?!\d)"), 0,
     lambda s: v.valid_iban_pl(s.upper() if s.upper().startswith("PL") else "PL" + s)),
    ("KARTA", re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)"), 0, v.luhn),
    # \w obejmuje litery Unicode (józef.świątek); lookbehind = start tylko na początku ciągu (liniowo)
    ("EMAIL", re.compile(r"(?<![\w.%+-])[\w.%+-]+@[\w-]+(?:\.[\w-]+)+"), 0, None),
    ("DOWOD", re.compile(r"(?<![A-Za-z0-9])[A-Z]{3} ?\d{6}(?!\d)"), 0, v.valid_id_card),
    ("PESEL", re.compile(r"(?<!\d)\d{6}[- ]?\d{5}(?!\d)"), 0, v.valid_pesel),
    ("NIP", re.compile(r"(?<!\d)(?:\d{3}[ -]\d{3}[ -]\d{2}[ -]\d{2}|\d{3}[ -]\d{2}[ -]\d{2}[ -]\d{3}|\d{10})(?!\d)"), 0,
     v.valid_nip),
    ("REGON", re.compile(r"(?<!\d)\d{14}(?!\d)"), 0, v.valid_regon),
    # 9 cyfr bez kontekstu to zwykle telefon lub liczba z logu: REGON 9-cyfrowy tylko po słowie „REGON”.
    ("REGON", re.compile(r"(?i)regon\D{0,12}?(\d{9})(?!\d)"), 1, v.valid_regon),
    ("TELEFON", re.compile(r"(?<!\d)(?:(?:\+|00)48[ -]?)?\d{3}[ -]?\d{3}[ -]?\d{3}(?!\d)"), 0, None),
    ("TELEFON", re.compile(r"(?<!\d)\(?\d{2}\)?[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)"), 0, None),
    ("TELEFON", re.compile(r"(?<!\d)(?:(?:\+|00)48[ -]?)?\d{3}[ -]\d{2}[ -]\d{2}[ -]\d{2}(?!\d)"), 0, None),
    # z kropkami: nie wewnątrz adresów IP / numerów wersji (192.168.100.200)
    ("TELEFON", re.compile(r"(?<![\d.])\d{3}\.\d{3}\.\d{3}(?!\d|\.\d)"), 0, None),
    ("DATA", re.compile(
        r"(?i)(?:\bur\.|urodz\w*|data urodzenia|born)\s{0,3}:?\s{0,3}"
        r"(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}-\d{2}-\d{2})"), 1, None),
]


def detect_structured(text: str, strict_phone: bool = False) -> list[Span]:
    """`strict_phone`: goły ciąg 9 cyfr nie jest telefonem (profil logs: PID-y, liczniki)."""
    accepted: list[Span] = []
    taken = IntervalSet()
    for category, pattern, group, validator in _RULES:
        for m in pattern.finditer(text):
            start, end = m.span(group)
            if validator is not None and not validator(_strip(m.group(group))):
                continue
            if strict_phone and category == "TELEFON" and re.fullmatch(r"\d{9}", m.group(group)):
                continue
            if taken.overlaps(start, end):
                continue
            taken.add(start, end)
            accepted.append(Span(category, start, end, _SRC))
    return sorted(accepted, key=lambda s: s.start)
