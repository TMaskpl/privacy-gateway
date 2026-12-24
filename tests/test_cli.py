import json
import os
import stat

from privacy_gateway.cli import main


def test_cli_anonymize_and_restore_roundtrip(tmp_path, capsys):
    src = tmp_path / "in.log"
    src.write_text("zgłoszenie PESEL 44051401359 mail jan@firma.pl\r\n", encoding="utf-8", newline="")
    out, mp, back = tmp_path / "out.txt", tmp_path / "map.json", tmp_path / "back.txt"

    assert main(["anonymize", str(src), "--no-ner", "-o", str(out), "--map", str(mp)]) == 0
    anon = out.read_bytes().decode()
    assert "44051401359" not in anon and "jan@firma.pl" not in anon and anon.endswith("\r\n")
    assert json.loads(mp.read_text())["PESEL_001"] == "44051401359"
    assert stat.S_IMODE(os.stat(mp).st_mode) == 0o600

    assert main(["restore", str(out), "--map", str(mp), "-o", str(back)]) == 0
    assert back.read_bytes() == src.read_bytes()


def test_cli_prints_to_stdout_and_report_to_stderr(tmp_path, capsys):
    src = tmp_path / "in.txt"
    src.write_text("PESEL 44051401359", encoding="utf-8")
    assert main(["anonymize", str(src), "--no-ner"]) == 0
    cap = capsys.readouterr()
    assert cap.out == "PESEL PESEL_001"
    assert "PESEL=1" in cap.err and "44051401359" not in cap.err


def test_cli_missing_model_fails_closed(tmp_path, capsys, monkeypatch):
    src = tmp_path / "in.txt"
    src.write_text("Jan Kowalski", encoding="utf-8")
    monkeypatch.setenv("PG_MODEL_DIR", str(tmp_path / "brak"))
    assert main(["anonymize", str(src)]) == 2
    cap = capsys.readouterr()
    assert cap.out == "" and "Kowalski" not in cap.err
