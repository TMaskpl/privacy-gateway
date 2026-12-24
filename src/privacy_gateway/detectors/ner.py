"""NER: HerBERT PII (ONNX, CPU). Wagi pobiera scripts/fetch_models.py; w runtime bez sieci."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from privacy_gateway.stoplist import HONORIFICS, STOP_WORDS
from privacy_gateway.types import Span

MODEL_FILE = "model_quantized.onnx"
_LABEL_MAP = {"PER": "OSOBA", "LOC": "ADRES"}
_SYSLOG_PREFIX = re.compile(r"(?m)^[A-Z][a-z]{2} +\d{1,2} \d\d:\d\d:\d\d")


class NerUnavailable(RuntimeError):
    """NER jest wymagany, ale model nie jest dostępny. Nigdy nie zawiera treści wejścia."""


def mask_syslog_prefix(text: str) -> str:
    """Zastępuje prefiks syslog spacjami (offsety bez zmian), żeby `Jan 24` nie wyglądało jak osoba."""
    return _SYSLOG_PREFIX.sub(lambda m: " " * len(m.group(0)), text)


def split_windows(token_count: int, size: int = 480, overlap: int = 64) -> list[tuple[int, int]]:
    windows: list[tuple[int, int]] = []
    start = 0
    while start < token_count:
        end = min(start + size, token_count)
        windows.append((start, end))
        if end == token_count:
            break
        start += size - overlap
    return windows


def normalize_spans(text: str, spans: list[Span]) -> list[Span]:
    """Przycina białe znaki i scala sąsiednie spany tej samej kategorii (≤2 znaki odstępu: spacje, przecinek)."""
    out: list[Span] = []
    for s in sorted(spans, key=lambda x: x.start):
        a, b = s.start, s.end
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b - 1].isspace():
            b -= 1
        if a >= b:
            continue
        prev = out[-1] if out else None
        if prev and prev.category == s.category and a - prev.end <= 2 and text[prev.end:a].strip(" ,") == "":
            out[-1] = Span(prev.category, prev.start, b, prev.source, min(prev.score, s.score))
        else:
            out.append(Span(s.category, a, b, s.source, s.score))
    return out


def drop_stoplisted(text: str, spans: list[Span], ignore: frozenset[str] | set[str] = frozenset()) -> list[Span]:
    blocked = STOP_WORDS | frozenset(ignore)
    out: list[Span] = []
    for s in spans:
        start = s.start
        for m in re.finditer(r"\S+", text[s.start:s.end]):
            if m.group(0).lower() in HONORIFICS:
                start = s.start + m.end()
            else:
                break
        start += len(text[start:s.end]) - len(text[start:s.end].lstrip())
        value = text[start:s.end].strip()
        if not value or value in blocked:
            continue
        out.append(Span(s.category, start, s.end, s.source, s.score))
    return out


class NerDetector:
    def __init__(self, model_dir: Path, ignore: frozenset[str] | set[str] = frozenset()) -> None:
        model_dir = Path(model_dir)
        files = [model_dir / MODEL_FILE, model_dir / "tokenizer.json", model_dir / "config.json"]
        if not all(f.is_file() for f in files):
            raise NerUnavailable("brak plików modelu NER (uruchom scripts/fetch_models.py)")
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            self._sess = ort.InferenceSession(str(files[0]), providers=["CPUExecutionProvider"])
            self._tok = Tokenizer.from_file(str(files[1]))
            # Okna tnie split_windows; tokenizer nie może po cichu ucinać tekstu do 512 tokenów.
            self._tok.no_truncation()
            self._tok.no_padding()
            self._id2 = {int(k): v for k, v in json.loads(files[2].read_text())["id2label"].items()}
        except Exception as exc:  # noqa: BLE001 - komunikat bez treści wejścia
            raise NerUnavailable(f"nie można załadować modelu NER: {type(exc).__name__}") from None
        self._inputs = [i.name for i in self._sess.get_inputs()]
        specials = self._tok.encode("a").ids
        self._cls, self._sep = specials[0], specials[-1]
        self._ignore = frozenset(ignore)

    def _predict_window(self, ids: list[int]) -> np.ndarray:
        full = np.array([[self._cls, *ids, self._sep]], dtype=np.int64)
        feed = {"input_ids": full, "attention_mask": np.ones_like(full)}
        if "token_type_ids" in self._inputs:
            feed["token_type_ids"] = np.zeros_like(full)
        logits = self._sess.run(None, feed)[0][0][1:-1]
        p = np.exp(logits - logits.max(-1, keepdims=True))
        return p / p.sum(-1, keepdims=True)

    def detect(self, text: str) -> list[Span]:
        if not text.strip():
            return []
        enc = self._tok.encode(mask_syslog_prefix(text), add_special_tokens=False)
        if enc.overflowing:
            raise NerUnavailable("tokenizer uciął tekst; wykrywanie byłoby niepełne")
        n = len(enc.ids)
        if n == 0:
            return []
        best_dist = [-1] * n
        probs: list[np.ndarray | None] = [None] * n
        for a, b in split_windows(n):
            p = self._predict_window(enc.ids[a:b])
            for i in range(a, b):
                dist = min(i - a, b - 1 - i)
                if dist > best_dist[i]:
                    best_dist[i], probs[i] = dist, p[i - a]
        spans: list[Span] = []
        cur: list | None = None
        for (a, b), row in zip(enc.offsets, probs):
            k = int(row.argmax())
            tag = self._id2[k]
            if a == b or tag == "O":
                cur = None
                continue
            bio, ent = tag.split("-", 1)
            cat = _LABEL_MAP.get(ent)
            if cat is None:
                cur = None
                continue
            if bio == "B" or cur is None or cur[0] != cat:
                cur = [cat, a, b, float(row[k])]
                spans.append(cur)  # type: ignore[arg-type]
            else:
                cur[2] = b
                cur[3] = min(cur[3], float(row[k]))
        raw = [Span(c, a, b, "ner", s) for c, a, b, s in spans]  # type: ignore[misc]
        # stoplista przed scaleniem (inaczej „Proxmox, Grafana” staje się jednym spanem) i po nim (tytuły)
        kept = drop_stoplisted(text, raw, self._ignore)
        return drop_stoplisted(text, normalize_spans(text, kept), self._ignore)
