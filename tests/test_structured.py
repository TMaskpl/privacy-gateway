from privacy_gateway.detectors.structured import detect_structured


def found(text):
    return {(s.category, s.text(text)) for s in detect_structured(text)}


def test_pesel_plain_and_with_dash():
    assert ("PESEL", "44051401359") in found("PESEL: 44051401359.")
    assert ("PESEL", "900101-12349") in found("nr 900101-12349 w systemie")


def test_pesel_bad_checksum_ignored():
    assert not [c for c, _ in found("numer 44051401358") if c == "PESEL"]


def test_phone_variants():
    for t in ["+48 600 100 200", "600-100-200", "600100200", "(22) 123 45 67", "0048 600 100 200"]:
        assert ("TELEFON", t) in found(f"tel. {t} koniec"), t


def test_phone_not_matched_inside_pesel():
    res = found("PESEL 44051401359")
    assert ("PESEL", "44051401359") in res
    assert not [c for c, _ in res if c == "TELEFON"]


def test_nip_with_dashes():
    assert ("NIP", "526-025-02-74") in found("NIP 526-025-02-74")
    assert ("NIP", "5260250274") in found("NIP: 5260250274")


def test_regon_14_always_9_only_with_context():
    assert ("REGON", "12345678512347") in found("podmiot 12345678512347")
    assert ("REGON", "123456785") in found("REGON: 123456785")
    assert not [c for c, _ in found("kod 123456785") if c == "REGON"]


def test_iban_with_spaces():
    t = "konto PL61 1090 1014 0000 0712 1981 2874 w banku"
    assert ("IBAN", "PL61 1090 1014 0000 0712 1981 2874") in found(t)
    assert ("IBAN", "61109010140000071219812874") in found("rachunek 61109010140000071219812874")


def test_card_luhn():
    assert ("KARTA", "4111 1111 1111 1111") in found("karta 4111 1111 1111 1111")
    assert not [c for c, _ in found("karta 4111 1111 1111 1112") if c == "KARTA"]


def test_email():
    assert ("EMAIL", "jan.kowalski+test@firma.com.pl") in found("pisz: jan.kowalski+test@firma.com.pl!")


def test_id_card():
    assert ("DOWOD", "ABA 300000") in found("dowód ABA 300000")
    assert not [c for c, _ in found("kod ABA400000") if c == "DOWOD"]


def test_birthdate_requires_context():
    assert ("DATA", "01.01.1990") in found("ur. 01.01.1990")
    assert ("DATA", "1990-01-01") in found("data urodzenia: 1990-01-01")
    assert not [c for c, _ in found("Backup z dnia 01.01.1990 zakończony") if c == "DATA"]


def test_offsets_unicode():
    text = "😀 zażółć 😀 PESEL 44051401359 \U0001F600"
    spans = [s for s in detect_structured(text) if s.category == "PESEL"]
    assert len(spans) == 1 and spans[0].text(text) == "44051401359"
    assert spans[0].source == "rules"


def test_no_overlap_between_results():
    spans = sorted(detect_structured("PESEL 44051401359, tel 600 100 200, NIP 526-025-02-74"), key=lambda s: s.start)
    for a, b in zip(spans, spans[1:]):
        assert a.end <= b.start
