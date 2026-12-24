"""Pobiera wagi modelu NER (HerBERT PII) do models/herbert-pii/ i weryfikuje SHA-256.

Uruchamiać w buildzie / przy instalacji. W runtime nie ma połączeń sieciowych.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

REPO = "ArkadiuszPawlak/pczarnik-herbert-ner-polish-pii"
REVISION = "26cc98018d73ae0c815b8274612f42b6002191e7"
# plik w repo -> (nazwa lokalna, sha256)
FILES = {
    "onnx/model_quantized.onnx": ("model_quantized.onnx", "b06c6c8338028b57bec6e8af810ba31414690fc92e087036b7ccb9fda87efb2e"),
    "tokenizer.json": ("tokenizer.json", "3a690c2d605076ad3901d946d4c0145fbfb19fef2f01370c7388430aa9f31edf"),
    "config.json": ("config.json", "994b3f0309ec174ba5da984d3a4ddf8fa9944d9a0ca2a619557b2a225fdf5500"),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(dest: str = "models/herbert-pii") -> int:
    out = Path(dest)
    out.mkdir(parents=True, exist_ok=True)
    for remote, (local, expected) in FILES.items():
        target = out / local
        if not target.exists() or sha256(target) != expected:
            cached = hf_hub_download(REPO, remote, revision=REVISION)
            shutil.copyfile(cached, target)
        actual = sha256(target)
        if actual != expected:
            target.unlink()
            print(f"BŁĄD: suma SHA-256 {local} nie zgadza się z przypiętą", file=sys.stderr)
            return 1
        print(f"ok  {local}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:2]))
