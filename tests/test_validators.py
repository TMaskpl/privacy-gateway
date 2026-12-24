from privacy_gateway.types import Span
from privacy_gateway import validators as v


def test_span_text_returns_slice():
    s = Span("PESEL", 3, 6, "rules")
    assert s.text("abcdefgh") == "def"
    assert s.score == 1.0


def test_valid_pesel_ok_and_bad():
    assert v.valid_pesel("44051401359") is True
    assert v.valid_pesel("44051401358") is False
    assert v.valid_pesel("4405140135") is False
    assert v.valid_pesel("4405140135a") is False


def test_valid_nip():
    assert v.valid_nip("5260250274") is True
    assert v.valid_nip("5260250275") is False
    assert v.valid_nip("526025027") is False


def test_valid_regon_9_and_14():
    assert v.valid_regon("123456785") is True
    assert v.valid_regon("123456786") is False
    assert v.valid_regon("12345678512347") is True
    assert v.valid_regon("12345678512348") is False
    assert v.valid_regon("1234567") is False


def test_valid_iban_pl():
    assert v.valid_iban_pl("PL61109010140000071219812874") is True
    assert v.valid_iban_pl("PL61109010140000071219812875") is False
    assert v.valid_iban_pl("DE89370400440532013000") is False


def test_luhn():
    assert v.luhn("4111111111111111") is True
    assert v.luhn("4111111111111112") is False
    assert v.luhn("") is False


def test_valid_id_card():
    assert v.valid_id_card("ABA300000") is True
    assert v.valid_id_card("ABA400000") is False
    assert v.valid_id_card("AB1300000") is False
    assert v.valid_id_card("ABA30000") is False
