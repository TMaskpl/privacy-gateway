# Privacy Gateway — instrukcja dla klienta

## Co dostajesz
Kontener, który stoi **u Ciebie** (serwer lub stacja robocza). Zanim tekst trafi do zewnętrznego modelu AI, kontener
zamienia dane osobowe i techniczne na tokeny (`OSOBA_001`, `PESEL_001`, `IP_001`). Odpowiedź modelu można odtworzyć do
oryginału, bo mapowanie zostaje tylko w pamięci kontenera.

## Uruchomienie
1. `docker compose up -d --build`
2. Podgląd: `http://localhost:8088/`
3. Logi techniczne: `PG_PROFILE=logs docker compose up -d`
4. Bramka dla narzędzi AI: ustaw `PG_UPSTREAM_URL`, a w narzędziu zmień adres API na `http://localhost:8088/v1`.

## Jak pracować bezpiecznie
- Wklejaj tekst do podglądu i sprawdź zaznaczenia. Trafienia „niepewne” wymagają potwierdzenia.
- Dla danych szczególnie wrażliwych (zdrowie, finanse klientów) zawsze używaj podglądu i ręcznej akceptacji.
- Dodaj do słownika nazwy wewnętrzne (serwery, projekty, klienci), które mają być zawsze ukryte.
- `session_id` traktuj jak hasło.

## Czego narzędzie nie robi
Nie gwarantuje wykrycia 100% danych. Nie analizuje obrazów, skanów i plików binarnych. Pseudonimizacja nie jest
anonimizacją w rozumieniu RODO. Szczegóły: README, sekcja „Skuteczność i granice”.
