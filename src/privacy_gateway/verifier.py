"""Weryfikator: drugi, niezależny model NER (piitier, Apache-2.0) czyta tekst PO anonimizacji.

Jeśli znajdzie w nim osobę, adres lub identyfikator, znaczy to, że pierwszy model (HerBERT) i reguły coś przeoczyły.
Tylko zgłasza podejrzenia; decyzję o blokadzie podejmuje bramka (PG_BLOCK_ON_RESIDUE).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from privacy_gateway.detectors.ner import NerUnavailable

MODEL_FILE = "model_int8.onnx"
CHUNK_CHARS = 6000  # okno modelu to 8192 tokenów; 6000 znaków mieści się z zapasem
_TOKEN = re.compile(r"\b[A-ZĄĆĘŁŃÓŚŹŻ]+_\d{3}\b")
_CTX = 24
# Etykiety piitier uznawane za dane identyfikujące (miejscowość, kwota, wiek, leki itp. pomijamy: zbyt głośne).
KINDS = {
    "OSOBA": "osoba", "IMIE": "osoba", "NAZWISKO": "osoba",
    "ADRES": "adres", "KOD_POCZTOWY": "adres",
    "PESEL": "numer", "NIP": "numer", "REGON": "numer", "NR_DOWODU": "numer", "NR_PASZPORTU": "numer",
    "NR_KARTY": "numer", "NR_RACHUNKU": "numer", "IBAN": "numer",
    "TELEFON": "kontakt", "EMAIL": "kontakt", "DATA_URODZENIA": "data urodzenia",
}


def blank_tokens(text: str) -> str:
    """Tokeny pseudonimizacji (OSOBA_001) zamienia na spacje; offsety bez zmian, a model nie widzi słowa „OSOBA”."""
    return _TOKEN.sub(lambda m: " " * len(m.group()), text)


def chunk_text(text: str, limit: int = CHUNK_CHARS) -> list[tuple[int, str]]:
    """Dzieli tekst na kawałki do `limit` znaków, tnąc na białych znakach; zwraca (offset, kawałek)."""
    out, pos = [], 0
    while pos < len(text):
        end = min(pos + limit, len(text))
        if end < len(text):
            cut = max(text.rfind("\n", pos, end), text.rfind(" ", pos, end))
            end = cut + 1 if cut > pos else end
        out.append((pos, text[pos:end]))
        pos = end
    return out


def entities_to_issues(text: str, entities: list[tuple[str, int, int]], ignore: frozenset[str]) -> list[dict[str, str]]:
    issues = []
    for label, a, b in entities:
        kind = KINDS.get(label)
        if kind is None or text[a:b].strip().lower() in ignore:
            continue
        ctx = text[max(0, a - _CTX):min(len(text), b + _CTX)].replace("\n", " ")
        issues.append({"kind": f"{kind} (weryfikator)", "context": ctx})
    return issues


class Verifier:
    def __init__(self, model_dir: Path | str, ignore: frozenset[str] | set[str] = frozenset()) -> None:
        d = Path(model_dir)
        files = [d / MODEL_FILE, d / "tokenizer.json", d / "config.json"]
        if not all(f.is_file() for f in files):
            raise NerUnavailable("brak plików modelu weryfikatora (uruchom scripts/fetch_models.py DEST piitier)")
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            self._sess = ort.InferenceSession(str(files[0]), providers=["CPUExecutionProvider"])
            self._tok = Tokenizer.from_file(str(files[1]))
            self._tok.no_padding()
            self._tok.no_truncation()
            self._id2 = {int(k): v for k, v in json.loads(files[2].read_text())["id2label"].items()}
        except Exception as exc:  # noqa: BLE001 - komunikat bez treści wejścia
            raise NerUnavailable(f"nie można załadować modelu weryfikatora: {type(exc).__name__}") from None
        self._inputs = [i.name for i in self._sess.get_inputs()]
        self._ignore = frozenset(w.lower() for w in ignore)

    def _entities(self, text: str) -> list[tuple[str, int, int]]:
        enc = self._tok.encode(text)
        ids = np.array([enc.ids], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": np.array([enc.attention_mask], dtype=np.int64)}
        if "token_type_ids" in self._inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        labels = self._sess.run(None, feed)[0][0].argmax(-1)
        out: list[list] = []
        cur: list | None = None
        for (a, b), lab in zip(enc.offsets, labels):
            if a == b:
                continue
            tag = self._id2[int(lab)]
            if tag == "O":
                cur = None
                continue
            bi, ent = tag.split("-", 1)
            if bi == "B" or cur is None or cur[0] != ent:
                cur = [ent, a, b]
                out.append(cur)
            else:
                cur[2] = b
        return [(e, a, b) for e, a, b in out]

    def verify(self, text: str) -> list[dict[str, str]]:
        work = blank_tokens(text)
        if not work.strip():
            return []
        issues: list[dict[str, str]] = []
        try:
            for offset, chunk in chunk_text(work):
                if not chunk.strip():
                    continue
                ents = [(e, a + offset, b + offset) for e, a, b in self._entities(chunk)]
                issues += entities_to_issues(text, ents, self._ignore)
        except NerUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001
            raise NerUnavailable(f"błąd weryfikatora: {type(exc).__name__}") from None
        return issues
