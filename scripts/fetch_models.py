"""Pobiera wagi modeli do models/ i weryfikuje SHA-256: `herbert` (NER, domyślnie) lub `piitier` (weryfikator).

Użycie: fetch_models.py [KATALOG] [herbert|piitier]

Uruchamiać w buildzie / przy instalacji. W runtime nie ma połączeń sieciowych.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

MODELS = {
    "herbert": {
        "repo": "ArkadiuszPawlak/pczarnik-herbert-ner-polish-pii",
        "revision": "26cc98018d73ae0c815b8274612f42b6002191e7",
        # plik w repo -> (nazwa lokalna, sha256)
        "files": {
            "onnx/model_quantized.onnx": ("model_quantized.onnx", "b06c6c8338028b57bec6e8af810ba31414690fc92e087036b7ccb9fda87efb2e"),
            "tokenizer.json": ("tokenizer.json", "3a690c2d605076ad3901d946d4c0145fbfb19fef2f01370c7388430aa9f31edf"),
            "config.json": ("config.json", "994b3f0309ec174ba5da984d3a4ddf8fa9944d9a0ca2a619557b2a225fdf5500"),
        },
        "default_dest": "models/herbert-pii",
    },
    "piitier": {  # Apache-2.0, drugi niezależny model (weryfikator)
        "repo": "emgiezet/piitier",
        "revision": "04e50590175ab88ca91fa5f648c367b3cf41d6cb",
        "files": {
            "model_int8.onnx": ("model_int8.onnx", "3af52e57cdd0b466fae6556cb5cbe0836f6a3f5aba56f6a4f3e9322d2719d471"),
            "tokenizer.json": ("tokenizer.json", "593b1b4cccf135beacad3364ff020343f7ec52ae147ead4deca9f69298275fce"),
            "config.json": ("config.json", "950c1d217d54b872734acb560f24b007102f4857a0a6da1cc0c8f2c4a32960d7"),
        },
        "default_dest": "models/piitier",
    },
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(dest: str | None = None, name: str = "herbert") -> int:
    spec = MODELS[name]
    out = Path(dest or spec["default_dest"])
    out.mkdir(parents=True, exist_ok=True)
    for remote, (local, expected) in spec["files"].items():
        target = out / local
        if not target.exists() or sha256(target) != expected:
            cached = hf_hub_download(spec["repo"], remote, revision=spec["revision"])
            shutil.copyfile(cached, target)
        actual = sha256(target)
        if actual != expected:
            target.unlink()
            print(f"BŁĄD: suma SHA-256 {local} nie zgadza się z przypiętą", file=sys.stderr)
            return 1
        print(f"ok  {local}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
