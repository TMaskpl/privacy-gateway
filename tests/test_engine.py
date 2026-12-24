from pathlib import Path

import pytest

from privacy_gateway.detectors.ner import NerDetector, NerUnavailable
from privacy_gateway.engine import Engine, InputTooLarge
from privacy_gateway.sessions import SessionNotFound, SessionStore

MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "herbert-pii"
needs_model = pytest.mark.skipif(not (MODEL_DIR / "model_quantized.onnx").exists(), reason="brak wag modelu")


def rules_engine(**kw):
    return Engine(ner=None, store=SessionStore(), **kw)


def test_rules_only_mode_explicit():
    r = rules_engine().anonymize("PESEL 44051401359, tel. 600 100 200, mail a@b.pl")
    assert r.text == "PESEL PESEL_001, tel. TELEFON_001, mail EMAIL_001"
    assert r.report == {"PESEL": 1, "TELEFON": 1, "EMAIL": 1}


def test_same_session_keeps_tokens_and_restores():
    e = rules_engine()
    a = e.anonymize("PESEL 44051401359")
    b = e.anonymize("znowu 44051401359 oraz NIP 5260250274", session_id=a.session_id)
    assert b.session_id == a.session_id
    assert "PESEL_001" in b.text and "NIP_001" in b.text
    assert e.restore("odp: PESEL_001 i NIP_001", a.session_id) == "odp: 44051401359 i 5260250274"


def test_new_sessions_are_independent():
    e = rules_engine()
    assert e.anonymize("44051401359").session_id != e.anonymize("44051401359").session_id


def test_unknown_session_raises():
    with pytest.raises(SessionNotFound):
        rules_engine().anonymize("tekst", session_id="nie-ma")
    with pytest.raises(SessionNotFound):
        rules_engine().restore("OSOBA_001", "nie-ma")


@pytest.mark.parametrize("text", ["", "   ", "\n\n", "\t \r\n"])
def test_empty_and_whitespace_input(text):
    r = rules_engine().anonymize(text)
    assert r.text == text and r.report == {}


def test_crlf_preserved():
    r = rules_engine().anonymize("PESEL 44051401359\r\nlinia 2\r\n")
    assert r.text == "PESEL PESEL_001\r\nlinia 2\r\n"


def test_input_too_large_and_error_has_no_text():
    secret = "SEKRET44051401359" * 3
    with pytest.raises(InputTooLarge) as ei:
        rules_engine(max_chars=10).anonymize(secret)
    assert "SEKRET" not in str(ei.value) and "SEKRET" not in repr(ei.value)


def test_fail_closed_when_ner_expected_but_missing(tmp_path):
    with pytest.raises(NerUnavailable):
        Engine.from_env({"PG_NER": "on", "PG_MODEL_DIR": str(tmp_path)})


def test_from_env_rules_only_and_defaults():
    e = Engine.from_env({"PG_NER": "off", "PG_MAX_CHARS": "50", "PG_TTL": "5"})
    assert e.ner_enabled is False
    with pytest.raises(InputTooLarge):
        e.anonymize("x" * 51)


def test_ner_failure_at_runtime_is_not_swallowed():
    class Broken:
        def detect(self, text):
            raise NerUnavailable("boom")

    with pytest.raises(NerUnavailable):
        Engine(ner=Broken(), store=SessionStore()).anonymize("Jan Kowalski")


@needs_model
def test_anonymize_full_example():
    e = Engine(ner=NerDetector(MODEL_DIR), store=SessionStore())
    text = "Jan Kowalski, ul. Kwiatowa 15/3, 40-001 Katowice, PESEL 44051401359, tel. 600 100 200."
    r = e.anonymize(text)
    for secret in ("Kowalski", "Kwiatowa", "44051401359", "600 100 200"):
        assert secret not in r.text
    assert r.report == {"OSOBA": 1, "ADRES": 1, "PESEL": 1, "TELEFON": 1}
    assert e.restore(r.text, r.session_id) == text


def test_detect_returns_resolved_spans_without_creating_session():
    e = rules_engine()
    text = "PESEL 44051401359 oraz tel. 600 100 200"
    spans = e.detect(text)
    assert [(s.category, s.text(text)) for s in spans] == [("PESEL", "44051401359"), ("TELEFON", "600 100 200")]
    assert len(e._store) == 0
