from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from privacy_gateway.detectors.ner import NerUnavailable
from privacy_gateway.engine import Engine, InputTooLarge
from privacy_gateway.pseudonymize import Mapping, restore


def _read(path: str) -> str:
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def _write(path: str | None, text: str) -> None:
    if path is None:
        sys.stdout.write(text)
        return
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def _write_private(path: str, data: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(data)
    os.chmod(path, 0o600)  # mapa zawiera oryginały — tylko właściciel


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pg", description="Lokalna anonimizacja polskich danych osobowych")
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("anonymize", help="zamień dane osobowe na tokeny")
    a.add_argument("file")
    a.add_argument("--no-ner", action="store_true", help="tylko reguły (bez imion, nazwisk i adresów)")
    a.add_argument("--profile", choices=Engine.PROFILES, help="docs (domyślnie) lub logs (IP, MAC, hosty, sekrety, loginy)")
    a.add_argument("-o", "--output")
    a.add_argument("--map", help="zapisz mapowanie token->oryginał (plik 0600; zawiera dane wrażliwe)")
    r = sub.add_parser("restore", help="odtwórz oryginały na podstawie mapy")
    r.add_argument("file")
    r.add_argument("--map", required=True)
    r.add_argument("-o", "--output")
    args = parser.parse_args(argv)

    try:
        if args.cmd == "anonymize":
            env = dict(os.environ)
            if args.no_ner:
                env["PG_NER"] = "off"
            if args.profile:
                env["PG_PROFILE"] = args.profile
            engine = Engine.from_env(env)
            result = engine.anonymize(_read(args.file))
            _write(args.output, result.text)
            if args.map:
                _write_private(args.map, json.dumps(engine._store.get(result.session_id).items(), ensure_ascii=False))
            print(" ".join(f"{k}={v}" for k, v in sorted(result.report.items())) or "brak trafień", file=sys.stderr)
        else:
            mapping = Mapping.from_items(json.loads(Path(args.map).read_text(encoding="utf-8")))
            _write(args.output, restore(_read(args.file), mapping))
    except NerUnavailable as exc:
        print(f"BŁĄD: {exc}", file=sys.stderr)
        return 2
    except InputTooLarge as exc:
        print(f"BŁĄD: {exc}", file=sys.stderr)
        return 3
    except OSError as exc:
        print(f"BŁĄD pliku: {type(exc).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
