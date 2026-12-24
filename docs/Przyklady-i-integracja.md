# Przykłady użycia i integracja

Trzy scenariusze testowe (dane wyłącznie syntetyczne) leżą w `examples/`. Wszystkie wyniki poniżej to rzeczywiste odpowiedzi kontenera.

## Uruchomienie

```bash
docker compose up -d --build                  # profil docs (dokumenty), http://localhost:8088/
PG_PROFILE=logs docker compose up -d          # profil logs (logi techniczne)
curl -s localhost:8088/health
```

## Test 1: pismo od klienta (`examples/01-pismo-od-klienta.txt`, profil `docs`)

Maskowane: osoby (2), telefony (2), e-mail, NIP, IBAN, adres, PESEL.

```text
w imieniu firmy Kowalczyk i Wspólnicy sp. z o.o. (NIP NIP_001) ... Osobą do kontaktu jest OSOBA_001, tel. TELEFON_001,
e-mail: EMAIL_001. Prosimy o zwrot nadpłaty na rachunek IBAN_001. ... pod numer TELEFON_002 lub pisać na adres: ADRES_001.
Z poważaniem OSOBA_002, Prezes Zarządu, PESEL PESEL_001
```

**Granica:** nazwa firmy („Kowalczyk i Wspólnicy sp. z o.o.”) nie jest danymi osobowymi i **nie jest maskowana**. Jeśli ma zostać ukryta, dodaj ją do słownika (`mask:`).

## Test 2: CV (`examples/02-cv.txt`, profil `docs`)

Maskowane: imię i nazwisko kandydatki, data urodzenia, adres, telefon, e-mail, PESEL oraz osoby wymienione w doświadczeniu.

**Granice:** miasto za kodem pocztowym („Kraków”) i nazwy firm zostają. Pracodawcy dodaj do słownika, jeśli są wrażliwi.

## Test 3: log Proxmox (`examples/03-log-proxmox.log`, profil `logs`)

```text
Dec 24 05:02:44 HOST_001 sshd[2211]: Failed password for LOGIN_001 from IP_001 port 51122 ssh2
Dec 24 05:02:51 HOST_001 pvedaemon[881]: <root@pam> starting task UPID:HOST_001:0000:vzdump:101: user=LOGIN_002
Dec 24 05:04:02 HOST_002 kernel: eth0: link up, mac MAC_001, gateway IP_003
Dec 24 05:05:15 HOST_003 app[77]: connect to HOST_004:5432 password=SEKRET_001 token=SEKRET_002
Dec 24 05:06:00 HOST_003 app[77]: mail wysłany do EMAIL_001, klient OSOBA_001, tel. TELEFON_001
```

Test wykrył wyciek nazwy węzła w identyfikatorze zadania `UPID:<węzeł>:…`. Jest naprawiony (test regresji w `tests/test_logs_detectors.py`).

## Integracja A: bramka zgodna z OpenAI API (najprostsza)

Ustaw adres modelu docelowego i skieruj aplikację na bramkę zamiast na dostawcę:

```bash
PG_UPSTREAM_URL=https://api.openai.com docker compose up -d
```

```python
from openai import OpenAI
client = OpenAI(base_url="http://localhost:8088/v1", api_key="TWÓJ_KLUCZ")   # klucz przechodzi do upstream, nie jest zapisywany
r = client.chat.completions.create(model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Napisz maila do Anny Wiśniewskiej-Nowak, tel. +48 601 234 567."}])
print(r.choices[0].message.content)   # odpowiedź z odtworzonymi danymi
```

Sprawdzony przebieg (atrapa modelu na upstream):

```text
Aplikacja wysyła:        Napisz maila do Anny Wiśniewskiej-Nowak (tel. +48 601 234 567) w sprawie umowy.
Model zewnętrzny widzi:  Napisz maila do OSOBA_001 (tel. TELEFON_001) w sprawie umowy.
Aplikacja dostaje:       odpowiedź z imieniem i telefonem odtworzonymi z mapowania (które nie opuszcza kontenera)
```

Każde narzędzie z polem „base URL” (LangChain, LlamaIndex, n8n, Open WebUI, Hermes, własny skrypt) działa tak samo. Ograniczenia: brak `stream=true` (HTTP 400), obrazy/audio/pliki są odrzucane (HTTP 400), nieznane pola żądania też.

**Gdy aplikacja (np. Hermes) działa na innym serwerze:** kontener nasłuchuje tylko na `127.0.0.1`. Nie otwieraj go na sieć bez uwierzytelnienia. Użyj tunelu SSH (`ssh -L 8088:127.0.0.1:8088 host-bramki`) albo uruchom bramkę na tym samym hoście co aplikacja.

## Integracja B: ręcznie, dowolny kanał (gdy aplikacja nie pozwala zmienić adresu API)

Kroki: oczyść tekst, wyślij go czymkolwiek (Hermes, e-mail, ChatGPT w przeglądarce), odtwórz odpowiedź w tej samej sesji.

```bash
R=$(curl -s localhost:8088/anonymize -H 'content-type: application/json' -d @- <<< "$(jq -Rs '{text:.}' examples/01-pismo-od-klienta.txt)")
echo "$R" | jq -r .text                 # to wklej / wyślij dalej
SID=$(echo "$R" | jq -r .session_id)    # traktuj jak hasło; sesja żyje PG_TTL sekund (domyślnie 1 h)
# ... odpowiedź modelu z tokenami OSOBA_001 itd. w pliku odpowiedz.txt ...
curl -s localhost:8088/restore -H 'content-type: application/json' \
  -d "$(jq -Rs --arg sid "$SID" '{text:., session_id:$sid}' odpowiedz.txt)" | jq -r .text
```

Interaktywnie: otwórz `http://localhost:8088/`, wklej tekst, sprawdź zaznaczenia i skopiuj wynik.

Pipeline w skrypcie (np. Hermes raportuje po anonimizacji): wywołaj `/anonymize`, wyślij `text` do modelu, na odpowiedzi wywołaj `/restore`. Jeśli odpowiedź ma tylko trafić do człowieka z tokenami (bez odtwarzania), sesji nie potrzebujesz.

## Dobre praktyki
- Profil `docs` dla pism i CV, `logs` dla logów.
- Nazwy firm, projektów i serwerów, które mają być ukryte, dodaj do słownika (`PG_DICTIONARY`).
- Przed wysłaniem czegokolwiek wrażliwego przejrzyj wynik w podglądzie. Żaden detektor nie wykrywa 100% danych.
