"""Sumy kontrolne polskich identyfikatorów. Wszystkie funkcje przyjmują ciąg bez separatorów."""

from __future__ import annotations


def _digits(s: str, n: int | tuple[int, ...]) -> list[int] | None:
    sizes = (n,) if isinstance(n, int) else n
    if len(s) not in sizes or not (s.isascii() and s.isdigit()):
        return None
    return [int(c) for c in s]


def valid_pesel(s: str) -> bool:
    d = _digits(s, 11)
    if d is None:
        return False
    w = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    return (10 - sum(a * b for a, b in zip(d, w)) % 10) % 10 == d[10]


def valid_nip(s: str) -> bool:
    d = _digits(s, 10)
    if d is None:
        return False
    w = (6, 5, 7, 2, 3, 4, 5, 6, 7)
    c = sum(a * b for a, b in zip(d, w)) % 11
    return c != 10 and c == d[9]


def valid_regon(s: str) -> bool:
    d = _digits(s, (9, 14))
    if d is None:
        return False
    w = (8, 9, 2, 3, 4, 5, 6, 7) if len(d) == 9 else (2, 4, 8, 5, 0, 9, 7, 3, 6, 1, 2, 4, 8)
    c = sum(a * b for a, b in zip(d, w)) % 11 % 10
    return c == d[-1]


def valid_iban_pl(s: str) -> bool:
    if len(s) != 28 or not s.startswith("PL") or not s[2:].isdigit() or not s.isascii():
        return False
    rearranged = s[4:] + s[:4]
    num = "".join(str(int(c, 36)) for c in rearranged)
    return int(num) % 97 == 1


def luhn(s: str) -> bool:
    if not s or not (s.isascii() and s.isdigit()):
        return False
    total = 0
    for i, c in enumerate(reversed(s)):
        n = int(c)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def valid_id_card(s: str) -> bool:
    if len(s) != 9 or not s.isascii() or not (s[:3].isalpha() and s[:3].isupper() and s[3:].isdigit()):
        return False
    vals = [ord(c) - 55 for c in s[:3]] + [int(c) for c in s[3:]]
    w = (7, 3, 1, 9, 7, 3, 1, 7, 3)
    check = vals[3]
    total = sum(v * x for i, (v, x) in enumerate(zip(vals, w)) if i != 3)
    return total % 10 == check
