# FAQ: prywatność i anonimizacja

**Czy moje dane opuszczają firmę przed oczyszczeniem?** Nie. Wykrywanie działa lokalnie, na CPU, bez połączeń sieciowych
(poza opcjonalną bramką, która wysyła już oczyszczony tekst).

**Czy model AI w chmurze zobaczy imiona, PESEL, adresy IP?** Dostaje tylko tokeny. Mapowanie token → wartość nie opuszcza kontenera.

**Czy to w pełni anonimizacja?** Nie. To pseudonimizacja odwracalna. Jeśli zniszczysz sesję (restart kontenera, upłynie
czas życia), odtworzenie oryginałów nie jest już możliwe.

**Co jeśli narzędzie czegoś nie wykryje?** To możliwe: żaden detektor nie ma 100% skuteczności. Dlatego jest podgląd,
blokada przy niepewnych trafieniach, słownik klienta i raport skuteczności (`scripts/eval_recall.py`).

**Skąd model NER?** HerBERT PII (licencja CC-BY-4.0), pobierany w buildzie z przypiętą rewizją i sumą SHA-256.

**Czy logi serwera zawierają mój tekst?** Nie. Treść nie jest logowana, wyjątki są zamieniane na komunikaty bez treści.
