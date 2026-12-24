from pathlib import Path

import pytest

from corpus import build_corpus, evaluate
from privacy_gateway.detectors.ner import NerDetector
from privacy_gateway.engine import Engine
from privacy_gateway.sessions import SessionStore

MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "herbert-pii"
pytestmark = [pytest.mark.model, pytest.mark.skipif(not (MODEL_DIR / "model_quantized.onnx").exists(), reason="brak wag modelu")]


@pytest.fixture(scope="module")
def result():
    return evaluate(Engine(NerDetector(MODEL_DIR), SessionStore()), build_corpus())


def test_corpus_is_deterministic():
    assert build_corpus(7) == build_corpus(7)
    assert len(build_corpus(7)) > 150


@pytest.mark.parametrize("cat", ["PESEL", "NIP", "REGON", "IBAN", "KARTA", "EMAIL", "TELEFON"])
def test_structured_recall_is_total(result, cat):
    assert result["categories"][cat]["recall"] == 1.0, result["problems"]


@pytest.mark.parametrize("cat", ["OSOBA", "ADRES"])
def test_ner_recall_threshold(result, cat):
    assert result["categories"][cat]["recall"] >= 0.95, result["problems"]


def test_false_positives_on_negatives_bounded(result):
    assert result["fp_negatives"] <= 4, result["problems"]
