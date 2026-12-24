# Skargi: szkic odpowiedzi z AI przez Privacy Gateway (n8n + Gmail + Claude)

Scenariusz: osoba obsługująca skargi dostaje kilkadziesiąt maili dziennie. Automat czyta mail, **anonimizuje go lokalnie**, prosi model Claude Haiku o kategorię, pilność i szkic odpowiedzi, odtwarza dane i zapisuje **szkic** w Gmailu. Człowiek sprawdza i wysyła.

```text
Gmail (etykieta „Skargi-test”) → n8n → Privacy Gateway → Claude (tylko tokeny) → bramka odtwarza dane → szkic w Gmailu
```

## Pliki
- `workflow-skargi.json`: import do n8n (generowany przez `build_workflow.py`).
- `prompt-systemowy.md`: prompt (uzupełnij nazwę firmy, termin i politykę reklamacji w `[…]`, potem uruchom `python3 build_workflow.py`).
- `lib.js`, `lib.test.js`: logika węzłów (`node --test lib.test.js`).
- `docker-compose.server.yml`: bramka obok istniejącego n8n.

## Uruchomienie
1. **Bramka w sieci n8n.** Na serwerze: sklonuj repo, `N8N_NETWORK=<sieć n8n> docker compose -p pg-skargi -f examples/n8n-skargi/docker-compose.server.yml up -d --build`. Bramka nie publikuje portów.
2. **Gmail:** utwórz etykietę `Skargi-test` oraz filtr: dla testowych maili „Pomiń skrzynkę odbiorczą” + „Zastosuj etykietę Skargi-test”. Jeśli skrzynka obsługuje też inne automaty, które czytają INBOX, to pominięcie INBOX chroni prawdziwe maile przed kolizją.
3. **n8n, credentiale:** *Header Auth* o nazwie „Klucz Anthropic”: Name = `Authorization`, Value = `Bearer <klucz API Anthropic>` (wpisujesz Ty). *Gmail OAuth2* z uprawnieniem do odczytu i tworzenia szkiców.
4. **Import** `workflow-skargi.json`. W węźle „Nowa skarga (etykieta)” wybierz etykietę `Skargi-test` i credential Gmail, w „Claude przez Privacy Gateway” credential „Klucz Anthropic”, w „Zapisz szkic w Gmailu” credential Gmail. Zapisz i opublikuj (Publish).
5. **Test:** wyślij do skrzynki 5–6 syntetycznych skarg (PESEL, adres, telefon, groźba sądu, mail z załącznikiem). W ciągu minuty w Szkicach pojawią się odpowiedzi.

## Zabezpieczenia w workflow
- Szkic, nie wysyłka. Maile z groźbą prawną, załącznikiem lub niejasne dostają baner **⚠ DO CZŁOWIEKA** na górze szkicu.
- Załączniki nie są pobierane ani wysyłane do modelu (bramka i tak odrzuca pliki).
- Cytowana historia wątku jest obcinana przed wysłaniem do bramki, treść limitowana do 6000 znaków.
- Awaria bramki lub NER = błąd węzła, mail zostaje bez szkicu (fail-closed). Brak pola `do_czlowieka` w odpowiedzi modelu traktowany jest jak „do człowieka”.
- Workflow nie zapisuje danych wykonań (w n8n byłby tam pełny mail).
- Prompt każe ignorować polecenia zawarte w mailu klienta.

## Granice
Pseudonimizacja nie jest anonimizacją w rozumieniu RODO: potrzebna umowa powierzenia z dostawcą modelu i wpis w rejestrze czynności. Przed produkcją sprawdź 30–50 prawdziwych skarg i dodaj nazwy firm i produktów do słownika bramki. Szkic czyta zawsze człowiek.
