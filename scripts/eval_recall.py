"""Raport czułości (znaki) i precyzji per kategoria na syntetycznym korpusie.

Użycie: python scripts/eval_recall.py [--no-ner] [--json]
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from corpus import build_corpus, evaluate  # noqa: E402
from privacy_gateway.engine import Engine  # noqa: E402


def main(argv: list[str]) -> int:
    env = dict(os.environ)
    if "--no-ner" in argv:
        env["PG_NER"] = "off"
    env.setdefault("PG_MODEL_DIR", str(ROOT / "models" / "herbert-pii"))
    corpus = build_corpus()
    result = evaluate(Engine.from_env(env), corpus)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    fmt = lambda x: "  -  " if x is None else f"{x:.3f}"  # noqa: E731
    print(f"próbek: {len(corpus)}, negatywów: {result['negatives']}, fałszywe trafienia na negatywach: {result['fp_negatives']}")
    print(f"{'kategoria':<10}{'recall':>8}{'precision':>11}")
    for cat, v in result["categories"].items():
        print(f"{cat:<10}{fmt(v['recall']):>8}{fmt(v['precision']):>11}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
