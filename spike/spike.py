"""Spike: porównanie modeli NER (piitier, HerBERT PII) na syntetycznym korpusie PL. Wyrzucany eksperyment."""
import json, random, time, sys
import numpy as np, onnxruntime as ort
from tokenizers import Tokenizer
from faker import Faker

random.seed(7)
fk = Faker("pl_PL"); Faker.seed(7)

# odmienione formy (narzędnik/dopełniacz/celownik) — ręcznie, bo Faker daje tylko mianownik
DECLINED = [("Jan Kowalski", ["Jana Kowalskiego", "Janowi Kowalskiemu", "Janem Kowalskim"]),
            ("Anna Nowak", ["Anny Nowak", "Annie Nowak", "Anną Nowak"]),
            ("Piotr Wiśniewski", ["Piotra Wiśniewskiego", "Piotrowi Wiśniewskiemu", "Piotrem Wiśniewskim"]),
            ("Katarzyna Zielińska", ["Katarzyny Zielińskiej", "Katarzynie Zielińskiej", "Katarzyną Zielińską"]),
            ("Marek Lewandowski", ["Marka Lewandowskiego", "Markowi Lewandowskiemu", "Markiem Lewandowskim"])]

PERSON_T = ["Zgłoszenie od {P} dotyczy braku dostępu do udziału sieciowego.",
            "user={P} zalogował się z nowego urządzenia",
            "Użytkownik {P} nie może się zalogować do systemu.",
            "Klient: {P}, umowa nr 2024/118, status: aktywna",
            "Dzwonił {P} w sprawie awarii serwera plików.",
            "Wniosek urlopowy pracownika {P} został zaakceptowany.",
            "Faktura wystawiona dla {P} została opłacona.",
            "ticket #4411 assigned to {P}, priority high",
            "Proszę o kontakt z {P} w sprawie backupu.",
            "Konto {P} zostało zablokowane po 5 próbach logowania."]
ADDR_T = ["Adres dostawy: {A}.", "Klient zamieszkały: {A}, tel. kontaktowy w systemie.",
          "Serwisant ma dojechać na adres {A} do godz. 14.", "Siedziba firmy mieści się pod adresem {A}.",
          "address={A} (zweryfikowany)", "Odbiór sprzętu: {A}"]
BOTH_T = ["Pracownik {P}, adres {A}, prosi o zmianę danych.",
          "Zamówienie dla {P}, dostawa: {A}."]
NEG = ["Jan 24 04:50:01 node pvestatd[1234]: got timeout",
       "sshd[2211]: Failed password for invalid user admin from <ip> port 51122 ssh2",
       "pbs: backup of VM 105 (qemu) finished successfully in 00:12:44",
       "kernel: EXT4-fs (dm-3): mounted filesystem with ordered data mode",
       "Proxmox Backup Server datastore PBS02 verification OK",
       "dnsmasq-dhcp[882]: DHCPACK(vmbr1) <ip> <mac> laptop-biuro",
       "systemd[1]: Started Daily apt download activities.",
       "smartd: Device: /dev/sda, 1 Currently unreadable (pending) sectors",
       "cron[991]: (root) CMD (/usr/bin/php /var/www/artisan schedule:run)",
       "Backup maszyny wirtualnej zakończony powodzeniem, rozmiar 42 GB",
       "Serwer Hermes wysłał raport poranny na Telegram",
       "Dysk /dev/sdb zapełniony w 91%, zalecane czyszczenie",
       "Zarząd firmy zatwierdził budżet na zakup nowych serwerów",
       "Kopia zapasowa bazy PostgreSQL wykonana, repozytorium Gitea dostępne"]

def person(): return random.choice([f"{fk.first_name()} {fk.last_name()}", random.choice(DECLINED)[0]] + [f for _, fs in DECLINED for f in fs[:1]])
def addr():
    return random.choice([f"ul. {fk.street_name()} {random.randint(1,120)}/{random.randint(1,50)}, {fk.postcode()} {fk.city()}",
                          f"{fk.street_address()}, {fk.city()}",
                          f"os. {fk.street_name()} {random.randint(1,40)}, {fk.city()}"])

def build():
    out = []
    for _ in range(80):
        t = random.choice(PERSON_T); p = person()
        i = t.index("{P}"); s = t.replace("{P}", p)
        out.append((s, [("PERSON", i, i + len(p))]))
    for _ in range(50):
        t = random.choice(ADDR_T); a = addr()
        i = t.index("{A}"); s = t.replace("{A}", a)
        out.append((s, [("ADDRESS", i, i + len(a))]))
    for _ in range(30):
        t = random.choice(BOTH_T); p, a = person(), addr()
        s = t.replace("{P}", p).replace("{A}", a)
        out.append((s, [("PERSON", s.index(p), s.index(p) + len(p)), ("ADDRESS", s.index(a), s.index(a) + len(a))]))
    for n in NEG: out.append((n, []))
    return out

class Model:
    def __init__(self, name, onnx, tok, cfg, mapping):
        self.name = name
        self.s = ort.InferenceSession(onnx, providers=["CPUExecutionProvider"])
        self.t = Tokenizer.from_file(tok)
        self.id2 = {int(k): v for k, v in json.load(open(cfg))["id2label"].items()}
        self.map = mapping; self.names = [i.name for i in self.s.get_inputs()]
    def spans(self, text):
        self.t.no_padding(); e = self.t.encode(text); ids = np.array([e.ids], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": np.array([e.attention_mask], dtype=np.int64)}
        if "token_type_ids" in self.names: feed["token_type_ids"] = np.zeros_like(ids)
        lab = self.s.run(None, feed)[0][0].argmax(-1)
        res, cur = [], None
        for (a, b), l in zip(e.offsets, lab):
            if a == b: continue
            tag = self.id2[int(l)]
            if tag == "O": cur = None; continue
            bi, ent = tag.split("-", 1); cat = self.map.get(ent)
            if cat is None: cur = None; continue
            if bi == "B" or cur is None or cur[0] != cat:
                cur = [cat, a, b]; res.append(cur)
            else: cur[2] = b
        return [tuple(x) for x in res]

def evaluate(m, corpus):
    tp = {"PERSON": 0, "ADDRESS": 0}; gold = dict(tp); pred = dict(tp); fp_neg = 0; miss = []; t0 = time.time()
    for text, g in corpus:
        sp = m.spans(text)
        gm = {c: set() for c in tp}; pm = {c: set() for c in tp}
        for c, a, b in g: gm[c] |= set(range(a, b))
        for c, a, b in sp: pm[c] |= set(range(a, b))
        for c in tp:
            gold[c] += len(gm[c]); pred[c] += len(pm[c]); tp[c] += len(gm[c] & pm[c])
        if not g and sp: fp_neg += 1; miss.append(("FP", text, sp))
        for c, a, b in g:
            cover = len(set(range(a, b)) & pm[c]) / (b - a)
            if cover < 0.99: miss.append(("MISS", text[a:b], round(cover, 2)))
    dt = (time.time() - t0) / len(corpus) * 1000
    r = {c: (tp[c] / gold[c], tp[c] / max(pred[c], 1)) for c in tp}
    return r, fp_neg, dt, miss

if __name__ == "__main__":
    corpus = build()
    print("próbek:", len(corpus), "(negatywnych:", len(NEG), ")")
    models = [
        Model("piitier", "models/piitier/model_int8.onnx", "models/piitier/tokenizer.json", "models/piitier/config.json",
              {"IMIE": "PERSON", "NAZWISKO": "PERSON", "OSOBA": "PERSON", "ADRES": "ADDRESS", "KOD_POCZTOWY": "ADDRESS", "MIEJSCOWOSC": "ADDRESS"}),
        Model("herbert", "models/pczarnik-herbert-ner-polish-pii/onnx/model_quantized.onnx",
              "models/pczarnik-herbert-ner-polish-pii/tokenizer.json", "models/pczarnik-herbert-ner-polish-pii/config.json",
              {"PER": "PERSON", "LOC": "ADDRESS"}),
    ]
    for m in models:
        r, fp, dt, miss = evaluate(m, corpus)
        print(f"\n== {m.name}: {dt:.0f} ms/próbkę")
        for c, (rec, prec) in r.items(): print(f"  {c}: recall(znaki)={rec:.3f} precision(znaki)={prec:.3f}")
        print(f"  fałszywe trafienia na {len(NEG)} negatywach: {fp}")
        for x in miss[:12]: print("   ", x)
