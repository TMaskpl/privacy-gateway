"""Wyjątki dla NER: słowa, które model błędnie uznaje za osoby w logach i tekstach technicznych."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

# „Jan” celowo nie występuje: to częste imię; prefiks syslog (Jan 24 04:50:01) jest maskowany przed NER.
STOP_WORDS = frozenset(
    {"Hermes", "Proxmox", "Grafana", "Loki", "Prometheus", "Pan", "Pani",
     "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"}
)

# Zwroty grzecznościowe i tytuły: obcinane z początku trafienia, reszta (nazwisko) zostaje.
HONORIFICS = frozenset(
    {"pan", "pani", "panu", "pana", "panią", "panie", "dr", "mgr", "inż.", "prof.", "szanowny", "szanowna"}
)


@dataclass(frozen=True)
class Dictionary:
    """Słownik klienta (YAML): `ignore` (NER ma pomijać), `hosts` (zawsze HOST), `mask` (zawsze NAZWA)."""

    ignore: frozenset[str] = frozenset()
    hosts: frozenset[str] = frozenset()
    mask: frozenset[str] = frozenset()


def load_dictionary(path: str | Path | None) -> Dictionary:
    if not path:
        return Dictionary()
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    pick = lambda k: frozenset(str(x) for x in data.get(k, []))  # noqa: E731
    return Dictionary(pick("ignore"), pick("hosts"), pick("mask"))


def load_ignore(path: str | Path | None) -> frozenset[str]:
    return load_dictionary(path).ignore
