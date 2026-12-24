"""Niezależna druga kontrola tekstu po anonimizacji: proste, szerokie wzorce (niezależne od NER i walidatorów).

Zwraca podejrzane fragmenty; tylko informuje, niczego nie blokuje. Możliwe fałszywe alarmy (np. długie numery zamówień).
"""

from __future__ import annotations

import re

_TOKEN = re.compile(r"\b[A-ZĄĆĘŁŃÓŚŹŻ]+_\d{3}\b")
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b")
_EMAIL = re.compile(r"[\w.%+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,5}")
_IBAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\s?\d{2}(?:\s?\d{4}){3,7}(?!\d)")
_DIGITS = re.compile(r"(?<![\w])\+?\(?\d[\d\s().-]{6,28}\d(?![\w])")
_CTX = 18


def _blank(text: str, rx: re.Pattern[str]) -> str:
    return rx.sub(lambda m: " " * len(m.group()), text)  # zamiana na spacje zachowuje offsety


def find_residue(text: str) -> list[dict[str, str]]:
    work = _blank(_blank(text, _TOKEN), _DATE)
    out: list[dict[str, str]] = []
    seen: list[tuple[int, int]] = []

    def add(kind: str, m: re.Match[str]) -> None:
        if any(m.start() < e and s < m.end() for s, e in seen):
            return
        seen.append((m.start(), m.end()))
        a, b = max(0, m.start() - _CTX), min(len(text), m.end() + _CTX)
        out.append({"kind": kind, "context": text[a:b].replace("\n", " ")})

    for m in _EMAIL.finditer(work):
        add("e-mail", m)
    for m in _IBAN.finditer(work):
        add("IBAN", m)
    for m in _DIGITS.finditer(work):
        if sum(c.isdigit() for c in m.group()) >= 9:
            add("ciąg cyfr", m)
    return out
