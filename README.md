# Privacy Gateway

![License: MIT](https://img.shields.io/badge/license-MIT-blue) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue) ![Docker](https://img.shields.io/badge/docker-ready-2496ED) ![CPU only](https://img.shields.io/badge/runtime-CPU%20only-lightgrey)

Lokalna anonimizacja polskich danych osobowych **przed** wysłaniem tekstu do modelu zewnętrznego.
Działa offline, w jednym kontenerze, z API i CLI. Dane wykrywa lokalnie (reguły z sumami kontrolnymi + lekki model NER),
zamienia je na spójne tokeny (`OSOBA_001`, `PESEL_001`…), a odpowiedź modelu można odtworzyć do oryginału.

> Status: v0.2 — rdzeń osobowy, profil `logs`, podgląd w przeglądarce, bramka zgodna z OpenAI API, opcjonalny weryfikator (drugi model), dziennik audytowy i blokada przy podejrzeniu.

**Spis treści:** [Szybki start](#szybki-start-docker) · [Jak to działa](#jak-to-działa) · [Architektura i technologie](#architektura-i-technologie) · [Podgląd w przeglądarce](#podgląd-w-przeglądarce) · [Bramka OpenAI](#bramka-zgodna-z-openai-api) · [Weryfikator](#weryfikator-i-blokada-opcjonalne) · [Bezpieczeństwo](#bezpieczeństwo) · [Platformy](#obsługiwane-platformy) · [Skuteczność i granice](#skuteczność-i-granice)

English summary: a self-hosted container that detects Polish personal data (names, addresses, PESEL, NIP, IBAN, phone, e-mail)
and, in the `logs` profile, IPs, MACs, hostnames, secrets and logins; replaces them with consistent tokens before text goes to
an external LLM, and restores the originals in the answer. Offline at runtime, CPU only, no guarantee of 100% recall.

## Co wykrywa

| Kategoria | Metoda | Token |
|---|---|---|
| Imię i nazwisko | model NER (HerBERT PII) | `OSOBA_001` |
| Adres | model NER | `ADRES_001` |
| PESEL, NIP, REGON, IBAN (PL), karta płatnicza, numer dowodu | regex + suma kontrolna | `PESEL_001`, `NIP_001`, … |
| Telefon, e-mail | regex | `TELEFON_001`, `EMAIL_001` |
| Data urodzenia (po „ur.”, „data urodzenia”) | regex z kontekstem | `DATA_001` |
| Adres IPv4 / IPv6, MAC *(profil `logs`)* | regex + walidacja `ipaddress` | `IP_001`, `IPV6_001`, `MAC_001` |
| Nazwa hosta (FQDN, pole hosta w syslog, `host=`, słownik) *(profil `logs`)* | regex + słownik klienta | `HOST_001` |
| Sekrety: hasła, tokeny, JWT, `Bearer`, klucze AWS/GitHub, `user:hasło@` w URL, klucze prywatne *(profil `logs`)* | regex | `SEKRET_001` |
| Loginy (`user=`, `for … from`, `login:`; bez kont systemowych) *(profil `logs`)* | regex | `LOGIN_001` |
| Dowolne nazwy ze słownika klienta (`mask:`) | słownik | `NAZWA_001` |

## Szybki start (Docker)

```bash
docker compose up -d --build          # buduje obraz, pobiera model z weryfikacją SHA-256 (pierwszy build trwa kilka minut)
curl -s localhost:8088/health         # {"status":"ok","ner":"on","profile":"docs","verifier":"off"}
open http://localhost:8088/           # podgląd w przeglądarce (macOS; na Linuksie: xdg-open)

curl -s -X POST localhost:8088/anonymize -H 'content-type: application/json' \
  -d '{"text":"Jan Kowalski, PESEL 44051401359, tel. 600 100 200, ul. Kwiatowa 15/3, Katowice"}'
# {"text":"OSOBA_001, PESEL PESEL_001, tel. TELEFON_001, ADRES_001","session_id":"…","report":{…}}

curl -s -X POST localhost:8088/restore -H 'content-type: application/json' \
  -d '{"text":"Skontaktuj się z OSOBA_001","session_id":"<session_id z poprzedniej odpowiedzi>"}'
```

Port `8088` jest opublikowany na hoście od razu po `docker compose up`, więc podgląd działa w przeglądarce pod `http://localhost:8088/`.
Domyślnie nasłuchuje tylko na `127.0.0.1` (usługa nie ma uwierzytelniania i przetwarza dane osobowe, więc nie wystawiamy jej do sieci bez Twojej decyzji).
Aby udostępnić ją w sieci lokalnej, ustaw `PG_BIND=0.0.0.0` (np. `PG_BIND=0.0.0.0 docker compose up -d`) i postaw przed nią uwierzytelnianie (reverse proxy z logowaniem lub VPN). Przycisk kopiowania w podglądzie wymaga bezpiecznego kontekstu (`localhost` lub HTTPS), więc po zwykłym `http://adres-w-sieci:8088/` skopiujesz tekst ręcznie.
Inny port: `PG_PORT=9000 docker compose up -d`.

Mapowanie token → oryginał leży **wyłącznie w pamięci** kontenera
(`PG_TTL`, domyślnie 3600 s od ostatniego użycia sesji). Kontener działa jako użytkownik nie-root, z systemem plików
tylko do odczytu, bez uprawnień (`cap_drop: ALL`) i bez żadnych połączeń sieciowych w runtime.

Scenariusz „skargi → szkic odpowiedzi” (n8n + Gmail + Claude): [examples/n8n-skargi](examples/n8n-skargi/README.md).

Przykłady (pismo klienta, CV, log) i integracje z własnymi aplikacjami: [docs/Przyklady-i-integracja.md](docs/Przyklady-i-integracja.md).

## Profile

- **`docs`** (domyślny): dokumenty, maile, zgłoszenia. Imiona, nazwiska, adresy i identyfikatory.
- **`logs`** (`PG_PROFILE=logs` lub `pg anonymize --profile logs`): dodatkowo IP, MAC, hosty, sekrety i loginy; goły ciąg
  9 cyfr nie jest telefonem (PID-y i liczniki zostają), telefon musi mieć prefiks `+48`, separatory lub nawiasy.

Przykład przed i po (profil `logs`):

```text
Dec 24 05:02:44 srv-app01 sshd[2211]: Failed password for jkowalski from 203.0.113.9 port 51122
Dec 24 05:02:44 HOST_001 sshd[2211]: Failed password for LOGIN_001 from IP_001 port 51122
```

Słownik klienta (`PG_DICTIONARY=/etc/pg/dictionary.yaml`):

```yaml
ignore: [Hermes]        # słowa, których NER nie ma uznawać za osoby
hosts: [srv-web, srv-db01] # zawsze HOST
mask: [ProjektOrion]    # zawsze NAZWA
```

## Jak to działa

```mermaid
flowchart LR
  A[Aplikacja / n8n / człowiek] -->|tekst z danymi| R
  subgraph GW[Privacy Gateway: Twój serwer, bez internetu]
    direction TB
    R[1. Reguły z sumami kontrolnymi] --> N[2. Model NER: imiona, nazwiska, adresy]
    N --> M[3. Scalanie trafień i tokeny KATEGORIA_NNN]
    M --> V[4. Weryfikator: drugi model + kontrola wzorców]
  end
  V -->|tekst z tokenami| C[Model zewnętrzny]
  C -->|odpowiedź z tokenami| GW
  GW -->|odtworzone dane| A
```

1. **Reguły** (`detectors/structured.py`, `detectors/logs.py`, `validators.py`): wyrażenia regularne rozpoznają kształt danych, a walidatory sprawdzają sumy kontrolne (PESEL, NIP, REGON, IBAN mod 97, Luhn, dowód). Numer ze złą sumą nie jest maskowany jako PESEL. Profil `logs` dodaje IP, MAC, hosty, sekrety i loginy.
2. **Model NER** (`detectors/ner.py`): HerBERT PII w formacie ONNX (kwantyzowany), uruchamiany przez ONNX Runtime na CPU. Rozpoznaje imiona, nazwiska i adresy, których nie da się opisać regułą. Długie teksty są dzielone na okna; trafienia poniżej `PG_MIN_SCORE` są oznaczane jako niepewne.
3. **Scalanie i tokeny** (`resolve.py`, `pseudonymize.py`, `sessions.py`): nakładające się trafienia są rozstrzygane według priorytetu, a każda wartość dostaje spójny token (`OSOBA_001`). Mapowanie token → oryginał jest tylko w pamięci, z ograniczonym czasem życia (`PG_TTL`).
4. **Weryfikator** (`verifier.py`, `residue.py`, opcjonalny): drugi, niezależny model (piitier, Apache-2.0) i szeroka kontrola wzorców czytają tekst po anonimizacji. Wynik to ostrzeżenie albo, przy `PG_BLOCK_ON_RESIDUE=1`, odmowa wysyłki (HTTP 422).
5. **Odtworzenie** (`/restore`, bramka OpenAI): tokeny w odpowiedzi modelu są zamieniane z powrotem na oryginały.

## Architektura i technologie

| Element | Technologia |
|---|---|
| API | Python 3.12, FastAPI, uvicorn (`api.py`, `gateway.py`) |
| Wykrywanie danych strukturalnych | regex + walidatory sum kontrolnych |
| Wykrywanie imion i adresów | HerBERT PII (CC-BY-4.0), ONNX Runtime, tokenizers |
| Weryfikator | piitier (Apache-2.0), ONNX Runtime |
| Konfiguracja | zmienne środowiskowe `PG_*` (tabela poniżej) |
| Dziennik audytowy | pliki JSON lines `logs/YYYYMMDD.log` (`audit.py`) |
| Kontener | `python:3.12-slim`, użytkownik nie-root, `read_only`, `cap_drop: ALL` |
| Testy | pytest (ponad 200 testów), `node --test` dla przykładu n8n |

Modele są pobierane w buildzie z przypiętą rewizją i weryfikacją SHA-256 (`scripts/fetch_models.py`); w runtime nie ma żadnych połączeń sieciowych poza adresem modelu zewnętrznego, jeśli skonfigurowałeś bramkę (`PG_UPSTREAM_URL`).

## Bezpieczeństwo

- **Fail-closed:** brak lub awaria modelu NER oznacza odmowę, nie przepuszczenie tekstu. Kontener bez modelu się nie uruchamia.
- **Mapowanie tylko w pamięci**, kasowane po żądaniu bramki i po podglądzie; nie trafia do dziennika w trybie `masked`.
- **Biała lista pól** zapytania do modelu, limity rozmiaru i głębokości, brak obsługi obrazów i plików (HTTP 400).
- **Klucz API** modelu zewnętrznego jest przekazywany w nagłówku i nigdy nie jest zapisywany.
- **Brak uwierzytelniania** w samej usłudze: nie wystawiaj jej publicznie, użyj reverse proxy z logowaniem albo VPN.
- Zgłoszenia luk: biuro@tmask.pl.

## Podgląd w przeglądarce

Otwórz `http://localhost:8088/`. Wklejasz tekst, widzisz oryginał z zaznaczeniami i wersję oczyszczoną. Trafienia modelu NER
z wynikiem poniżej `PG_MIN_SCORE` (domyślnie 0,9) są oznaczone jako **niepewne**: przycisk „Kopiuj oczyszczony tekst” jest
zablokowany, dopóki każde z nich nie zostanie potwierdzone. Strona nie ładuje zasobów zewnętrznych (CSP `default-src 'self'`),
a serwer nie zapisuje oryginału.

## Bramka zgodna z OpenAI API

Ustaw `PG_UPSTREAM_URL` (np. `https://api.openai.com`) i skieruj swoje narzędzie na `http://localhost:8088/v1`:

```bash
curl -s localhost:8088/v1/chat/completions -H "Authorization: Bearer $OPENAI_API_KEY" -H 'content-type: application/json' \
  -d '{"model":"gpt-4o-mini","messages":[{"role":"user","content":"Napisz mail do Jana Kowalskiego, PESEL 44051401359"}]}'
```

Bramka anonimizuje wszystkie teksty w żądaniu (`messages`, w tym `name` i argumenty wywołań narzędzi, oraz `tools`, `metadata`,
`prediction`, `stop`, `response_format`, `user` i klucze słowników), wysyła do upstream i odtwarza tokeny w odpowiedzi.
Z nagłówkiem `X-PG-Debug: 1` odpowiedź zawiera dodatkowo blok `privacy_gateway` (raport wykryć, wysłane wiadomości, wynik niezależnej kontroli resztek).
Pola spoza listy znanych pól dają HTTP 400 `unsupported_field`. Sesja z oryginałami jest kasowana po każdym żądaniu. Klucz API przechodzi w nagłówku i nie jest zapisywany. **To jedyny tryb, w którym
kontener łączy się z siecią.** Ograniczenia: brak strumieniowania (`stream=true` → HTTP 400), obrazy, audio i pliki dają HTTP 400
`binary_content_not_supported` (świadomie przepuścisz je przez `PG_ALLOW_BINARY=1`, wtedy nie są analizowane), błąd anonimizacji lub NER blokuje wysyłkę (HTTP 503), błąd upstream daje HTTP 502.

## Weryfikator i blokada (opcjonalne)

Drugi, niezależny model NER (piitier, Apache-2.0, ok. 310 MB) czyta tekst **po anonimizacji**. Jeśli znajdzie w nim osobę, adres lub identyfikator, to znaczy, że reguły i HerBERT coś przeoczyły. Włączenie: zbuduj obraz z `WITH_VERIFIER=1` i ustaw `PG_VERIFIER=on`. Podejrzenia trafiają do bloku kontroli (`residue`) razem z prostą kontrolą wzorców (e-mail, IBAN, długie ciągi cyfr). Domyślnie bramka **tylko informuje**. Z `PG_BLOCK_ON_RESIDUE=1` przy podejrzeniu zwraca HTTP 422 `residue_detected` i **nic nie wysyła do modelu zewnętrznego**. Na korpusie syntetycznym weryfikator zgłasza resztki w 99% przypadków, gdy HerBERT jest wyłączony, i fałszywy alarm w ok. 4% poprawnie zamaskowanych próbek (wynik zawyżony: dane syntetyczne). Kosztuje ok. 17 ms na wiadomość i ok. 0,5 GB RAM.

## Dziennik audytowy (opcjonalny)

Gdy ustawisz `PG_LOG_DIR`, bramka zapisuje po jednej linii JSON na zdarzenie do pliku `YYYYMMDD.log` (w compose katalog `./logs` na hoście).
Linia zawiera czas, endpoint, status, czas obsługi, adres klienta, raport wykryć oraz: **co przyszło** (`received`), **co poszło do modelu**
(`sent_upstream`), **co model odpowiedział** (`upstream_reply`) i **co odesłano** (`returned_restored`). Nagłówki (klucz API) nie są zapisywane.

> **Uwaga:** tryb `PG_LOG_CONTENT=full` zapisuje także oryginały, czyli dane osobowe. Plik ma prawa 0600, ale sam staje się zbiorem danych
> osobowych: ogranicz dostęp, ustaw retencję (`PG_LOG_RETENTION_DAYS`, domyślnie 30 dni) i ujmij go w dokumentacji RODO. Tryb `masked`
> zapisuje tylko postać zanonimizowaną. Wyłączony domyślnie (brak `PG_LOG_DIR` = brak plików).

### Zmienne środowiskowe

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `PG_PROFILE` | `docs` | `docs` lub `logs` |
| `PG_MIN_SCORE` | `0.9` | próg „niepewne” dla trafień NER w podglądzie |
| `PG_ALLOW_BINARY` | — | `1` przepuszcza obrazy/audio/pliki w bramce bez analizy (ryzyko wycieku) |
| `PG_UPSTREAM_URL` | — | adres upstream bramki (puste = bramka wyłączona, HTTP 503) |
| `PG_LOG_DIR` | — | katalog dziennika audytowego (puste = wyłączony) |
| `PG_LOG_CONTENT` | `full` | `full` (z oryginałami) lub `masked` (tylko tokeny) |
| `PG_LOG_RETENTION_DAYS` | `30` | po ilu dniach usuwać stare pliki |
| `PG_BIND` | `127.0.0.1` | adres nasłuchu na hoście; `0.0.0.0` udostępnia usługę w sieci (brak uwierzytelniania) |
| `PG_PORT` | `8088` | port opublikowany na hoście |
| `PG_VERIFIER` | `off` | `on` = drugi model sprawdza tekst po anonimizacji (obraz z `WITH_VERIFIER=1`) |
| `PG_BLOCK_ON_RESIDUE` | `0` | `1` = przy podejrzeniu blokuje wysyłkę do modelu zewnętrznego (HTTP 422) |
| `PG_NER` | `on` | `off` = tylko reguły (bez imion, nazwisk, adresów); musi być wybrane jawnie |
| `PG_MODEL_DIR` | `models/herbert-pii` (w obrazie `/models/herbert-pii`) | katalog z wagami |
| `PG_TTL` | `3600` | czas życia sesji w sekundach |
| `PG_MAX_CHARS` | `200000` | maksymalna długość tekstu (większy → HTTP 413) |
| `PG_MAX_SESSIONS` | `1000` | maks. liczba równoczesnych sesji (powyżej → HTTP 429) |
| `PG_DICTIONARY` | — | plik YAML słownika klienta: `ignore`, `hosts`, `mask` (patrz wyżej; w compose zamontuj plik i ustaw zmienną) |

Gdy `PG_NER=on`, a model jest niedostępny, serwis **nie startuje** (a błąd w trakcie pracy daje HTTP 503). Tekst nigdy
nie jest po cichu przepuszczany bez sprawdzenia.

## CLI

```bash
pip install -e .                        # lub: uv pip install -e .
python scripts/fetch_models.py          # wagi do models/herbert-pii/
pg anonymize raport.log -o czysty.log --map mapa.json   # mapa zawiera dane wrażliwe (plik 0600)
pg restore odpowiedz.txt --map mapa.json
pg anonymize raport.log --no-ner        # tylko reguły
```

## Obsługiwane platformy

| Platforma | Status | Uwagi |
|---|---|---|
| Linux x86_64 (amd64) | sprawdzone | działa na serwerze produkcyjnym (VM, procesor bez `x86-64-v2`); dlatego zależność `numpy<2` |
| macOS Apple Silicon (arm64), Docker Desktop | sprawdzone | test dymny, przykłady i obraz z weryfikatorem |
| Linux arm64 (np. serwery ARM) | nie sprawdzone | powinno działać: obraz bazowy i zależności mają paczki dla arm64 |
| Windows (Docker Desktop), Raspberry Pi | nie sprawdzone | |

Obraz budujesz lokalnie (`docker compose up -d --build`); Docker wybiera architekturę hosta. Gotowego, wieloarchitekturowego obrazu w rejestrze na razie nie publikujemy. Wagi modeli są niezależne od procesora, a do działania wystarcza CPU (bez karty graficznej). Na starszych procesorach x86 czas odpowiedzi może być dłuższy, nie został zmierzony.

## Zmierzone zasoby (Docker, Apple Silicon)

- Rozmiar obrazu: 673 MB (ok. 1 GB z weryfikatorem).
- RAM kontenera w spoczynku z załadowanym modelem: ok. 254 MiB (ok. 810 MiB z weryfikatorem, zmierzone na serwerze).
- Czas wykrywania: kilka milisekund na krótką linię (CPU).

## Skuteczność i granice

Wyniki `python scripts/eval_recall.py` (korpus syntetyczny, 233 próbki, ziarno 7):

| Kategoria | Czułość (znaki) | Precyzja |
|---|---|---|
| PESEL, NIP, REGON, IBAN, karta, e-mail, telefon, adres, imię i nazwisko | 1,000 | 0,99–1,00 |

**Nie traktuj tych liczb jako gwarancji.** Korpus jest mały i syntetyczny, a model NER był trenowany na podobnych
zdaniach, więc wynik jest zawyżony. Na prawdziwych dokumentach czułość będzie niższa i trzeba ją zmierzyć na własnych,
niezależnych danych klienta.

- **Żaden detektor nie wykrywa 100%.** Dla danych szczególnie wrażliwych używaj podglądu i ręcznej akceptacji.
- **Identyfikatory o ścisłej strukturze** (PESEL, NIP, REGON, IBAN, karta, dowód) są wykrywane regułami z sumą kontrolną:
  numer z błędną sumą nie jest maskowany.
- **Imiona, nazwiska, adresy** wykrywa model NER (HerBERT PII). W M1 różne formy tej samej osoby
  („Jan Kowalski”, „Jana Kowalskiego”) dostają **osobne tokeny**; spójność po lematyzacji nie jest zaimplementowana.
- **Loginy** typu `jkowalski` oraz nazwy użytkowników w logach nie są wykrywane w M1.
- **Pseudonimizacja to nie anonimizacja w rozumieniu RODO**: mapowanie token → oryginał istnieje (tylko w pamięci
  kontenera, z wygasaniem), a odpowiedź modelu można odtworzyć.
- Gołe ciągi 9 cyfr są traktowane jako telefon, więc w logach mogą być maskowane numery PID itp. (nadmiar, nie wyciek).
- REGON 9-cyfrowy jest rozpoznawany tylko po słowie „REGON”.
- **Nie są wykrywane** (przechodzą jawnie): PESEL zapisany grupami ze spacjami (`44 05 14 01 359`), data urodzenia słownie
  („1 lutego 1980”) lub po skrócie „DOB”, numer dowodu małymi literami.
- Odtwarzanie (`restore`) zamienia każdy **znany** token, także gdy w odpowiedzi modelu jest sklejony z tekstem. Token, który
  został wydany w sesji i pojawi się ponownie w kolejnym wejściu jako zwykły tekst, też zostanie odtworzony (celowo).
- `session_id` działa jak hasło (128 bitów): kto go zna, może odtworzyć oryginały i przedłuża czas życia sesji. Nie loguj go.
- `pg anonymize --map` zapisuje mapowanie (dane wrażliwe) na dysk, tylko na jawne żądanie, z uprawnieniami 0600.

## Autorzy

Daniel Niemczok <biuro@tmask.pl> (TMaskPL) — wspólnie z Claude (Anthropic).

## Licencje

Kod: MIT. Model NER pobierany osobno (CC-BY-4.0), zob. `NOTICE`.
