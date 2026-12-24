"""Detektory dla logów i konfiguracji: IP, MAC, hosty, sekrety, loginy. Wszystkie wzorce mają ograniczone kwantyfikatory."""

from __future__ import annotations

import ipaddress
import re

from privacy_gateway.stoplist import Dictionary
from privacy_gateway.types import Span

_SRC = "rules"
_SYSTEM_USERS = {"root", "daemon", "nobody", "www-data", "sshd", "admin", "bin", "sys", "sync", "games", "mail", "postgres",
                 "backup", "list", "irc", "proxy", "uucp", "man", "lp", "news", "messagebus", "ntp", "_apt"}
_TLD = "pl|com|net|org|eu|io|local|lan|cloud|de|ovh|internal|corp|home"

_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d|\.\d)")
_IPV6 = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}(?:(?:\d{1,3}\.){3}\d{1,3}|[0-9A-Fa-f]{0,4})(?![\w:]|\.\d)")
_MAC = re.compile(r"(?<![\w:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![\w:-])")
_FQDN = re.compile(rf"(?<![\w.@-])(?:[A-Za-z0-9](?:[A-Za-z0-9-]{{0,61}}[A-Za-z0-9])?\.)+(?:{_TLD})(?![\w-])", re.I)
_SYSLOG_HOST = re.compile(r"(?m)^[A-Z][a-z]{2} {1,2}\d{1,2} \d\d:\d\d:\d\d ([\w.-]{1,63})")
_ISO_HOST = re.compile(r"(?m)^\d{4}-\d\d-\d\dT[\d:.]{6,16}(?:Z|[+-]\d\d:?\d\d)? ([\w.-]{1,63})")
_HOST_KV = re.compile(r"(?i)\bhost(?:name)?=([\w.-]{2,63})")
_HOST_HEADER = re.compile(r"(?im)^host:[ \t]*([\w.-]{2,63})(?::\d{1,5})?[ \t]*$")
_UPID = re.compile(r"\bUPID:([\w.-]{2,63}):")

# Nazwa klucza z dowolnym prefiksem/sufiksem (DB_PASSWORD, client_secret, authToken, access_token), potem separator.
_KEY = (r"(?i)(?<![A-Za-z0-9])[\w-]{0,30}?(?:password|passwd|passphrase|pwd|secret|token|api[_-]?key|apikey|credentials?|"
        r"private[_-]?key)[\w-]{0,20}[\"']?\s{0,3}[:=]\s{0,3}")
_SECRETS: list[tuple[re.Pattern[str], int]] = [
    (re.compile(_KEY + r'"([^"\n]{1,256})"'), 1),
    (re.compile(_KEY + r"'([^'\n]{1,256})'"), 1),
    (re.compile(_KEY + r"([^\s\"',;]{1,256})"), 1),
    (re.compile(r"(?i)(?<![\w-])--(?:password|passwd|token|secret|api-key)[ =]([^\s]{1,256})"), 1),
    (re.compile(r"(?i)\bauthorization\s{0,3}[:=]\s{0,3}(?:[A-Za-z]{2,20}\s+)?([^\s\"',;]{8,})"), 1),
    (re.compile(r"(?i)\bBearer\s{1,3}([A-Za-z0-9._~+/=-]{8,})"), 1),
    (re.compile(r"(?i)\bBasic\s{1,3}([A-Za-z0-9+/=]{8,})"), 1),
    (re.compile(r"(?<![\w-])eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}"), 0),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), 0),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"), 0),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"), 0),
    (re.compile(r"(?<![\w-])sk-[A-Za-z0-9_-]{20,}"), 0),
    (re.compile(r"(?<![\w-])AIza[0-9A-Za-z_-]{35}"), 0),
    (re.compile(r"(?<=://)([^\s/:@]{1,64}:[^\s/@]{1,128})(?=@)"), 1),
    (re.compile(r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----[\s\S]{0,8000}?-----END [A-Z ]{0,30}PRIVATE KEY-----"), 0),
]
_LOGINS = [
    re.compile(r"(?i)\b(?:user(?:name)?|login|uid|acct|account)\s{0,2}[=:]\s{0,2}[\"']?([\w.@-]{2,64})"),
    re.compile(r"(?i)\bfor (?:(?:invalid|illegal) user )?([\w.@-]{2,64}) from\b"),
    re.compile(r"(?i)\b(?:invalid user|illegal user|for user) ([\w.@-]{2,64})\b"),
]


def _is_system_user(name: str) -> bool:
    n = name.lower()
    return n in _SYSTEM_USERS or n.startswith("systemd-") or n.startswith("_")


def _words(words: frozenset[str]) -> re.Pattern[str] | None:
    if not words:
        return None
    alt = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    return re.compile(rf"(?<![\w-])(?:{alt})(?![\w-])", re.I)


def detect_dictionary(text: str, dictionary: Dictionary | None) -> list[Span]:
    """Słownik klienta (hosty, nazwy do maskowania); działa we wszystkich profilach."""
    d = dictionary or Dictionary()
    out: list[Span] = []
    for rx, cat in ((_words(d.hosts), "HOST"), (_words(d.mask), "NAZWA")):
        if rx:
            out += [Span(cat, m.start(), m.end(), _SRC) for m in rx.finditer(text)]
    return out


def detect_logs(text: str, dictionary: Dictionary | None = None) -> list[Span]:
    out: list[Span] = detect_dictionary(text, dictionary)

    def add(cat: str, m: re.Match[str], group: int = 0) -> None:
        a, b = m.span(group)
        if a < b:
            out.append(Span(cat, a, b, _SRC))

    for m in _IPV4.finditer(text):
        try:
            ip = ipaddress.IPv4Address(m.group(0))
        except ValueError:
            continue
        if not (ip.is_loopback or ip.is_unspecified):
            add("IP", m)
    for m in _IPV6.finditer(text):
        try:
            ip6 = ipaddress.IPv6Address(m.group(0))
        except ValueError:
            continue
        if not (ip6.is_loopback or ip6.is_unspecified):
            add("IPV6", m)
    for m in _MAC.finditer(text):
        add("MAC", m)
    for rx in (_FQDN,):
        for m in rx.finditer(text):
            add("HOST", m)
    for rx in (_SYSLOG_HOST, _ISO_HOST, _HOST_KV, _HOST_HEADER, _UPID):
        for m in rx.finditer(text):
            add("HOST", m, 1)
    for rx, group in _SECRETS:
        for m in rx.finditer(text):
            add("SEKRET", m, group)
    for rx in _LOGINS:
        for m in rx.finditer(text):
            if not _is_system_user(m.group(1)):
                add("LOGIN", m, 1)
    return out
