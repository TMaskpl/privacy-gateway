from pathlib import Path

import pytest

from privacy_gateway.detectors.ner import NerDetector

MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "herbert-pii"
pytestmark = [
    pytest.mark.model,
    pytest.mark.skipif(not (MODEL_DIR / "model_quantized.onnx").exists(), reason="brak wag: python scripts/fetch_models.py"),
]


@pytest.fixture(scope="module")
def ner():
    return NerDetector(MODEL_DIR)


def spans(ner, text):
    return [(s.category, s.text(text)) for s in ner.detect(text)]


def test_person_declined_forms(ner):
    t = "Wniosek złożył Jana Kowalskiego dnia wczoraj."
    assert ("OSOBA", "Jana Kowalskiego") in spans(ner, t)


def test_address_full(ner):
    t = "Adres dostawy: ul. Kwiatowa 15/3, 40-001 Katowice."
    assert any(c == "ADRES" and "Kwiatowa 15/3" in x and "Katowice" in x for c, x in spans(ner, t))


def test_name_at_window_boundary(ner):
    filler = "Serwer zakończył zadanie w terminie. " * 120
    for pad in range(0, 40):
        t = filler + "x" * pad + " Użytkownik Michał Zając zmienił hasło. " + filler
        assert ("OSOBA", "Michał Zając") in spans(ner, t), pad


def test_no_pii_in_plain_log_line(ner):
    t = "Jan 24 04:50:01 node pvestatd[1234]: got timeout"
    assert spans(ner, t) == []


def test_product_names_not_persons(ner):
    assert spans(ner, "Hermes wysłał raport; Proxmox, Grafana, Loki i Prometheus działają") == []
