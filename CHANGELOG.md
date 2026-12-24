# Changelog

## 0.2.0 — 2026-12-24
- Profil `logs`: IPv4/IPv6, MAC, hosty, sekrety, loginy, słownik klienta (`hosts`, `mask`, `ignore`).
- Podgląd w przeglądarce z blokadą kopiowania przy niepewnych trafieniach NER (`/`, `POST /preview`).
- Bramka zgodna z OpenAI Chat Completions (`/v1/chat/completions`, tryb opt-in, bez strumieniowania).
- Poprawki z przeglądu: liniowa złożoność detektorów, e-mail z polskimi znakami, `restore` sklejonych tokenów, brak treści
  w logach błędów, limit sesji `PG_MAX_SESSIONS`, typowe zapisy IBAN/NIP/telefonu.

## 0.1.0 — 2026-12-24
- Rdzeń osobowy: PESEL, NIP, REGON, IBAN, karta, dowód, telefon, e-mail, data urodzenia (reguły + sumy kontrolne),
  imię, nazwisko i adres (HerBERT PII, ONNX), pseudonimizacja odwracalna, API, CLI, Docker.
