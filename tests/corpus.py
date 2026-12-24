"""Syntetyczny korpus testowy (Faker pl_PL, stałe ziarno) i pomiar czułości. Żadnych prawdziwych danych."""

from __future__ import annotations

import random
from collections import defaultdict

from faker import Faker

Gold = list[tuple[str, int, int]]  # (kategoria, start, end)

PERSON_T = ["Zgłoszenie od {X} dotyczy braku dostępu do udziału sieciowego.", "user={X} zalogował się z nowego urządzenia",
            "Użytkownik {X} nie może się zalogować do systemu.", "Klient: {X}, umowa nr 2024/118, status: aktywna",
            "Dzwonił {X} w sprawie awarii serwera plików.", "Wniosek urlopowy pracownika {X} został zaakceptowany.",
            "Faktura wystawiona dla {X} została opłacona.", "ticket #4411 assigned to {X}, priority high",
            "Proszę o kontakt z {X} w sprawie backupu.", "Konto {X} zostało zablokowane po 5 próbach logowania."]
ADDR_T = ["Adres dostawy: {X}.", "Klient zamieszkały: {X}, kontakt w systemie.", "Serwisant ma dojechać na adres {X} do godz. 14.",
          "Siedziba firmy mieści się pod adresem {X}.", "address={X} (zweryfikowany)", "Odbiór sprzętu: {X}"]
DECLINED = ["Jana Kowalskiego", "Anny Nowak", "Piotra Wiśniewskiego", "Katarzyny Zielińskiej", "Marka Lewandowskiego",
            "Jan Kowalski", "Anna Nowak", "Piotr Wiśniewski"]
STRUCT_T = {
    "PESEL": "PESEL klienta: {X}, status aktywny", "NIP": "Faktura na NIP {X}", "REGON": "REGON: {X}",
    "IBAN": "Przelew na rachunek {X} wykonany", "KARTA": "karta {X} została odrzucona", "EMAIL": "Kontakt: {X} (preferowany)",
    "TELEFON": "Zadzwoń pod {X} po 15:00",
}
NEGATIVES = [
    "Jan 24 04:50:01 node pvestatd[1234]: got timeout", "Dec 24 06:00:11 node sshd[5]: Accepted publickey for root",
    "pbs: backup of VM 105 (qemu) finished successfully in 00:12:44", "kernel: EXT4-fs (dm-3): mounted filesystem with ordered data mode",
    "Proxmox Backup Server datastore PBS02 verification OK", "systemd[1]: Started Daily apt download activities.",
    "smartd: Device: /dev/sda, 1 Currently unreadable (pending) sectors", "Backup maszyny wirtualnej zakończony powodzeniem, rozmiar 42 GB",
    "Hermes wysłał raport; Proxmox, Grafana, Loki i Prometheus działają", "Dysk /dev/sdb zapełniony w 91%, zalecane czyszczenie",
    "Zarząd firmy zatwierdził budżet na zakup nowych serwerów", "Kopia zapasowa bazy PostgreSQL wykonana, repozytorium Gitea dostępne",
    "Biuro w Warszawie, serwerownia w Katowicach, kolokacja w Gravelines", "Serwer Hermes wysłał raport poranny na Telegram",
    "cron[991]: (root) CMD (/usr/bin/php /var/www/artisan schedule:run)",
]
HARD = [  # (tekst, [(kategoria, fragment)])
    ("Zgłosił się Kowalski z działu księgowości.", [("OSOBA", "Kowalski")]),
    ("JAN KOWALSKI zalogował się do VPN", [("OSOBA", "JAN KOWALSKI")]),
    ("From: Anna Wiśniewska <anna.wisniewska@firma.pl>", [("OSOBA", "Anna Wiśniewska"), ("EMAIL", "anna.wisniewska@firma.pl")]),
    ("Szanowna Pani Katarzyno, dziękujemy za zgłoszenie.", [("OSOBA", "Katarzyno")]),
    ("Mieszka w Katowicach przy Kwiatowej 15 m. 3.", [("ADRES", "Kwiatowej 15 m. 3")]),
    ("Adres: Kwiatowa 15/3, 40-001 Katowice", [("ADRES", "Kwiatowa 15/3, 40-001 Katowice")]),
    ("Wysłano do Marii Kowalczyk, ul. Długa 5, Gdańsk", [("OSOBA", "Marii Kowalczyk"), ("ADRES", "ul. Długa 5, Gdańsk")]),
    ("Opiekun umowy: dr Tomasz Grabowski, tel. 600 100 200", [("OSOBA", "Tomasz Grabowski"), ("TELEFON", "600 100 200")]),
    ("Przesyłka dla Zofii Kamińskiej-Nowak została doręczona", [("OSOBA", "Zofii Kamińskiej-Nowak")]),
    ("Użytkownik Michał Zając (dział IT) zmienił hasło", [("OSOBA", "Michał Zając")]),
    ("Reklamacja złożona przez Ewę Krawczyk, osiedle Słoneczne 12 m 4, Poznań",
     [("OSOBA", "Ewę Krawczyk"), ("ADRES", "osiedle Słoneczne 12 m 4, Poznań")]),
    ("Backup zakończony; operator: Wojciech Mazur, VM 105", [("OSOBA", "Wojciech Mazur")]),
    ("kontakt do administratora: Paweł Kozłowski, Rzeszów", [("OSOBA", "Paweł Kozłowski")]),
]


def _pesel(r: random.Random) -> str:
    d = f"{r.randint(50, 99):02d}{r.randint(1, 12):02d}{r.randint(1, 28):02d}{r.randint(0, 9999):04d}"
    w = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    return d + str((10 - sum(int(a) * b for a, b in zip(d, w)) % 10) % 10)


def _nip(r: random.Random) -> str:
    w = (6, 5, 7, 2, 3, 4, 5, 6, 7)
    while True:
        d = "".join(str(r.randint(0, 9)) for _ in range(9))
        c = sum(int(a) * b for a, b in zip(d, w)) % 11
        if c != 10:
            return d + str(c)


def _regon(r: random.Random) -> str:
    d = "".join(str(r.randint(0, 9)) for _ in range(8))
    return d + str(sum(int(a) * b for a, b in zip(d, (8, 9, 2, 3, 4, 5, 6, 7))) % 11 % 10)


def _iban(r: random.Random) -> str:
    bban = "".join(str(r.randint(0, 9)) for _ in range(24))
    check = 98 - int(bban + "252100") % 97
    raw = f"PL{check:02d}{bban}"
    return raw[:4] + " " + " ".join(raw[i:i + 4] for i in range(4, 28, 4))


def _card(r: random.Random) -> str:
    d = [r.randint(0, 9) for _ in range(15)]
    total = sum((x * 2 - 9 if x * 2 > 9 else x * 2) if i % 2 == 0 else x for i, x in enumerate(reversed(d)))
    full = "".join(map(str, d)) + str((10 - total % 10) % 10)
    return " ".join(full[i:i + 4] for i in range(0, 16, 4))


def build_corpus(seed: int = 7) -> list[tuple[str, Gold]]:
    r = random.Random(seed)
    Faker.seed(seed)
    fk = Faker("pl_PL")
    out: list[tuple[str, Gold]] = []

    def put(template: str, category: str, value: str) -> None:
        i = template.index("{X}")
        out.append((template.replace("{X}", value), [(category, i, i + len(value))]))

    for _ in range(60):
        put(r.choice(PERSON_T), "OSOBA", r.choice([f"{fk.first_name()} {fk.last_name()}", r.choice(DECLINED)]))
    for _ in range(40):
        put(r.choice(ADDR_T), "ADRES", r.choice([
            f"ul. {fk.street_name()} {r.randint(1, 120)}/{r.randint(1, 50)}, {fk.postcode()} {fk.city()}",
            f"{fk.street_address()}, {fk.city()}"]))
    makers = {"PESEL": _pesel, "NIP": _nip, "REGON": _regon, "IBAN": _iban, "KARTA": _card,
              "EMAIL": lambda rr: f"{fk.user_name()}@{fk.domain_name()}",
              "TELEFON": lambda rr: r.choice([f"+48 {r.randint(500, 899)} {r.randint(100, 999)} {r.randint(100, 999)}",
                                              f"{r.randint(500, 899)}-{r.randint(100, 999)}-{r.randint(100, 999)}"])}
    for cat, tmpl in STRUCT_T.items():
        for _ in range(15):
            put(tmpl, cat, makers[cat](r))
    for text, items in HARD:
        out.append((text, [(c, text.index(f), text.index(f) + len(f)) for c, f in items]))
    out += [(n, []) for n in NEGATIVES]
    return out


def evaluate(engine, corpus: list[tuple[str, Gold]]) -> dict:
    cats = defaultdict(lambda: {"gold": 0, "pred": 0, "tp": 0})
    fp_negatives, negatives, problems = 0, 0, []
    for text, gold in corpus:
        spans = engine.detect(text)
        g, p = defaultdict(set), defaultdict(set)
        for c, a, b in gold:
            g[c] |= set(range(a, b))
        for s in spans:
            p[s.category] |= set(range(s.start, s.end))
        for c in set(g) | set(p):
            cats[c]["gold"] += len(g[c])
            cats[c]["pred"] += len(p[c])
            cats[c]["tp"] += len(g[c] & p[c])
        if not gold:
            negatives += 1
            if spans:
                fp_negatives += 1
                problems.append(("FP", text, [(s.category, s.text(text)) for s in spans]))
        for c, a, b in gold:
            if len(set(range(a, b)) & p[c]) < (b - a):
                problems.append(("MISS", c, text[a:b]))
    table = {c: {"recall": v["tp"] / v["gold"] if v["gold"] else None, "precision": v["tp"] / v["pred"] if v["pred"] else None}
             for c, v in sorted(cats.items())}
    return {"categories": table, "negatives": negatives, "fp_negatives": fp_negatives, "problems": problems}
