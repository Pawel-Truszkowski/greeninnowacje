# Roadmapa implementacji MVP — Green Innowacje (Django)

## Context
PoC (`poc/`) został zaakceptowany jako makieta. Teraz budujemy **działający produkt, docelowo produkcyjny** (mentor: „Ważne to będzie prod! Stąd bezpieczeństwo i django”). Źródłem prawdy dla zakresu jest `spec/Specyfikacja_Wykonawcza_MVP_…md`. Specyfikacja pozwala zmienić stack, jeśli zachowamy kontrakty z §3–7 (schemat DB, API, integracje, cron, bezpieczeństwo). Django i DRF to spełniają.

Decyzje ustalone z Pawłem (22.09.2026):
- Backend: **Django**. Frontend: **szablony Django + vanilla JS i fetch do `/api/*` (DRF)**. Warstwę wizualną przenosimy z PoC. Mentor jeszcze nie potwierdził wyboru frontendu, ale API w DRF zostawia drogę do SPA.
- Zakres: **specyfikacja MVP**. PDF-y 1A2, 1A5 i 1A7 („Drzewo dla Pokoleń”: kody QR wydrukowane na sadzonkach przed rejestracją, zdjęcia, wpisy, porady sezonowe) trafiają do **Etapu 2**.
- Termin **30.09 = kamień milowy M1** (pionowy przekrój działający end-to-end). Reszta MVP w październiku.
- Hosting i repozytorium nie są jeszcze ustalone. Wszystko budujemy na Docker Compose, więc zadziała na dowolnym VPS.

## Stack
| Warstwa | Wybór | Po co |
|---|---|---|
| Runtime | Python 3.14 (z `.python-version`), **Django 5.2 LTS**, DRF; zależności przez **uv** (`pyproject.toml` + `uv.lock`) | LTS do 2028 |
| DB | PostgreSQL 16, psycopg 3 | zgodnie z §3 |
| Hasła | `argon2-cffi` (`Argon2PasswordHasher` jako pierwszy) | §7 |
| Konfiguracja | `django-environ`, zmienne z §2 (+ `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`) | |
| Rate limit | własny licznik w PostgreSQL (`core/ratelimit.py`, atomowy `INSERT … ON CONFLICT`), bez Redisa — `django-ratelimit` odrzucony: z cache w DB nie liczy atomowo | §7: 10/15 min/IP na logowanie i rejestrację, 30/min/user na podlanie |
| Nagłówki | `django-csp`, `SECURE_*`/HSTS w Django, TLS w Caddy | §7 |
| QR | `qrcode[pil]`, PNG w pamięci | §1 |
| Mapa | Leaflet 1.9 + markercluster **serwowane lokalnie z `static/`** (bez CDN, prostszy CSP) | |
| HTTP klient | `httpx` (timeout, retry z backoff) | §5 |
| Serwer | gunicorn + whitenoise, Caddy (reverse proxy + TLS) | |
| Cron | management commands i kontener `supercronic` w Compose | §6: bez kolejek |
| Testy/jakość | pytest-django, factory_boy, `respx` (mock API), ruff; CI w GitHub Actions | §9 |

## Architektura (aplikacje Django)
```
config/          settings (jeden moduł sterowany env), urls, wsgi
accounts/        User (custom), rejestracja/logowanie, uprawnienia (IsVolunteer/IsAdmin)
trees/           Locality, Tree, Watering, Assignment; status.py, geo.py, services.py; API + widoki
weather/         WeatherDaily, open_meteo.py, management commands fetch_weather / recompute_statuses
notifications/   EmailLog, digest (send_digests), szablony maili PL
panel/           panel admina aplikacji (/admin/*): użytkownicy, config, archiwizacja, stats, CSV
core/            Config (klucz-wartość + typowany accessor), middleware, wspólne szablony, wersja (version.py)
coordinator/     widok obszaru koordynatora (Etap 2)
education/       Baza wiedzy: SpeciesGuide, poradniki, film (Etap 2)
activity/        dziennik aktywności ActivityEvent + prune_activity (Prototyp drugi)
gamification/    punkty, poziomy, odznaki, ranking (Prototyp drugi)
templates/ static/   przeniesione z poc/ (styles.css, komponenty statusu); JS w plikach, NIE inline (CSP)
docker-compose.yml  Dockerfile  Caddyfile  .env.example
```

Kluczowe decyzje przy mapowaniu §3 na Django:
- **Custom User od pierwszej migracji**: UUID jako pk, `email` jako `USERNAME_FIELD` (unikalność bez rozróżniania wielkości liter przez `UniqueConstraint(Lower('email'))` zamiast `citext`), `display_name`, `role` ∈ {volunteer, admin}, `is_active`.
- **Kolizja `/admin/`**: specyfikacja wymaga `/admin/*` dla panelu aplikacji, więc Django admin przenosimy pod nieoczywisty URL z env i dajemy do niego dostęp tylko superuserowi.
- **`waterings` tylko do dopisywania**: model rzuca wyjątek przy update/delete, a migracja `RunSQL` dodaje trigger PostgreSQL blokujący UPDATE/DELETE. Działa nawet przy jednym użytkowniku bazy i pokrywa test integracyjny z §9.
- **Jeden aktywny opiekun**: `UniqueConstraint(fields=['tree'], condition=Q(ended_at__isnull=True))`, odpowiednik EXCLUDE z §3.
- **Pogoda UPSERT**: `bulk_create(update_conflicts=True, unique_fields=['locality','day'])`.
- **Algorytm statusu** (§6.2) jako czysta funkcja w `trees/status.py`, bez zapytań do DB. Dostaje dzień, konfigurację, opady per dzień, daty podlań i datę posadzenia/utworzenia, więc da się ją łatwo przetestować jednostkowo. Wywołują ją `recompute_statuses` i endpoint podlania.
- **Duplikat < 2 m**: najpierw wstępny filtr po bbox w SQL, potem haversine w `trees/geo.py`. W odpowiedzi 409 z danymi istniejącego drzewa, a `force=true` mimo to zapisuje.
- **IP za proxy**: rate limit liczony po prawdziwym IP klienta, przekazywanym przez Caddy w X-Forwarded-For; ufamy tylko Caddy.

---

## M1 — Pionowy przekrój (do 30.09) 🎯
**Cel do sprawdzenia:** skan QR → publiczna karta → logowanie → „Oznacz jako podlane” → status się zmienia. Wszystko działa w `docker compose up` na danych z seeda, a na serwerze testowym, jeśli do tego czasu będzie dostępny.

- [x] **22–23.09** — Repozytorium, Dockerfile i Compose (app, db), settings z env, **wszystkie modele i migracje** (w tym trigger append-only i seed `Config`), komenda `seed_demo` (2 miejscowości, 10+ drzew, podlania, pogoda, na bazie `poc/assets/data.js`), CI (ruff + pytest)
- [x] **24.09** — Auth: rejestracja (min. 10 znaków, argon2), logowanie i wylogowanie (sesja cookie, CSRF), rate limit, uprawnienia per rola; szkielet **testów macierzy endpoint × rola**; bazowy layout i nagłówek z PoC
- [x] **25.09** — `GET /api/trees` (bbox/status/locality, tylko aktywne), strona mapy (Leaflet + klastry, filtry z PoC); `GET /api/trees/{id}/public` + test „brak danych osobowych”; `/drzewo/{uuid}` (widok publiczny); `qr.png`
- [x] **28.09** — `status.py` + testy wszystkich przypadków brzegowych z §6.2; `POST …/waterings` (natychmiastowe przeliczenie, zwraca nowy status, toast „Dziękujemy!…”); karta rozszerzona; assign/unassign (409); `/moje-drzewa` (sortowanie wg §4)
- [x] **29.09** — Rejestracja drzewa: GPS z korektą pinezki, klient Nominatim (User-Agent, throttle, mock w testach), dopasowanie lub utworzenie miejscowości, 409 duplikatu + `force`, ekran sukcesu z QR
- [x] **30.09** — Stabilizacja, ręczne E2E ścieżek z §9, README (uruchomienie jedną komendą) — demo dla mentora do umówienia

**Poza M1 celowo:** pobieranie pogody z API (w M1 pogoda pochodzi z seeda), e-maile, panel admina aplikacji (w M1 wystarczy Django admin), statystyki i CSV, pełne utwardzenie produkcyjne.

## M2 — Pogoda i panel admina ✅ (25.09)
- [x] `weather/open_meteo.py`: zapytanie z §5.1, timeout 10 s, 3 próby z narastającą przerwą; 4xx bez ponawiania; brak odczytu zostaje `None`, nigdy 0 mm
- [x] `weather/services.py`: zapis z UPSERT po `(locality, day)`; tylko dni zakończone (dzisiejszy opad to jeszcze prognoza)
- [x] Komendy `fetch_weather` i `recompute_statuses` — idempotentne, z podsumowaniem na `stdout`, `--days`, `--locality`, `--dry-run`
- [x] Okno pogodowe kończy się **wczoraj**, więc ostrzeżenie o niepełnych danych znów oznacza realną lukę
- [x] Harmonogram: kontener `supercronic` z `deploy/crontab` (05:00 i 07:00, Europe/Warsaw), test wiążący wpisy z komendami Django
- [x] Backfill przy nowej miejscowości — po commicie transakcji, awaria API nie psuje rejestracji drzewa
- [x] Panel `/admin/*`: statystyki, drzewa (edycja, archiwizacja), użytkownicy (rola, aktywność, blokada na własnym koncie), progi suszy + „Przelicz statusy teraz”
- **Wynik osiągnięty:** statusy wynikają z prawdziwych opadów (15–21 mm w oknie przy progu 10 mm), a administrator zarządza bez zaglądania do bazy.

### Poza planem, po uwagach z przeglądu
- [x] Katalog gatunków (`TreeSpecies`) + lista wyboru w rejestracji z opcją „Inny”
- [x] Informacja o zalogowaniu (przycisk wylogowania z imieniem, pasek „Zalogowano”)
- [x] Wyróżnienie „moich” drzew na mapie i przycisk rejestracji
- [x] Zgodność panelu z makietą PoC (ikony, kolory, kolumna „bez opiekuna”, dwie listy)
- [x] Menu ☰ na telefonie (bez JavaScriptu) i mapa bez zależności od wysokości nagłówka

## M3 — Powiadomienia i eksport ✅ (29.09)
- [x] SMTP z env (zgodny z Brevo); dwa szablony PL z §5.3 (do wolontariusza o jego pilnych drzewach, zbiorczy dla administratorów)
- [x] Limit 1 e-mail na użytkownika dziennie, oparty o `EmailLog`; komenda `send_digests` (07:30) jako trzeci wpis w harmonogramie
- [x] ~~`GET /api/admin/stats` i ekran statystyk~~ — zrobione w M2 razem z panelem
- [x] Eksport CSV (drzewa, podlania, pogoda) w UTF-8 z BOM — `panel/export.py`, `/api/admin/export/*.csv`, strona `/admin/eksport`, 68 testów; pliki otwarte w Excelu i sprawdzone ręcznie (29.09, kryterium §9)
- **Wynik:** wolontariusz dostaje e-mail o suchych drzewach, administrator ma dane do raportu dla grantodawcy.
- Ustalenia digestu: administrator będący opiekunem pilnego drzewa dostaje **jeden** e-mail z dwiema sekcjami (limit 1/dzień obowiązuje też jego); dzienny limit zużywa tylko **udana** wysyłka (`EmailLog.ok=True`), więc ponowienie po awarii SMTP dokończy robotę; decyzję „kto dostaje który e-mail" podejmuje czysta funkcja `plan_digests()` — bez zapytań do bazy, jak `trees/status.py`.
- Ustalenia eksportu: separator `;` i przecinek dziesiętny, bo polski Excel dzieli na średniku i nie sumuje kolumny z kropką; wiersze noszą surowe wartości z modeli, a całą konwersję robi `format_value()` w jednym miejscu; eksport drzew zawiera **też** zarchiwizowane (raport roczny obejmuje to, co wycofano).

## M4 — Utwardzenie produkcyjne i wdrożenie (~3–10.10)
- [ ] Przejście przez checklistę z §7: HTTPS + HSTS, CSP (tylko domena kafelków), `X-Content-Type-Options`, `Referrer-Policy`, walidacja współrzędnych (granice Polski) i długości pól, rate limit na podlanie, bezpieczne cookies, `check --deploy` bez ostrzeżeń.
- [x] **Automatyczny deploy z GitHuba** (28.10) — w `ci.yml` po testach: obraz budowany w Actions i wysyłany do GHCR (`sha-<commit>` + `latest`), potem SSH na serwer: `compose pull` + `up -d --no-build` + sprawdzenie, czy strona odpowiada 200. Tylko `main`, sekrety w środowisku `production`, klucz hosta przypięty (`SSH_KNOWN_HOSTS`), token rejestru przez stdin i wylogowanie po pobraniu. Ręczny `deploy/deploy.sh` (rsync + build na serwerze) usunięty.
- [ ] Caddy w Compose; `pg_dump` o 03:00 + kopia poza serwer (rclone) + **sprawdzone przywracanie**.
- [ ] Dokumentacja: README, `.env.example` z opisem wszystkich zmiennych, instrukcja deployu na VPS, instrukcja administratora (PL).
- [ ] Pełny zestaw testów z §9, E2E na produkcji, przekazanie kont (MapTiler, SMTP) organizacji.
- **Wynik:** DoD spełnione, aplikacja działa na produkcji.

## Bufor (po M4)
Kalibracja progów suszy na prawdziwych danych, poprawki po pierwszych testach z wolontariuszami.

## Etap 2 (po MVP, do decyzji klienta)
Rola koordynatora; powiadomienia w aplikacji i Web Push; tryb offline (PWA + synchronizacja); z PDF-ów: pula kodów QR drukowanych przed rejestracją drzewa, wpisy uczestników, porady sezonowe, katalog gatunków i odmian owocowych, kilku opiekunów jednego drzewa.

### Postęp
- [x] **Powiadomienia w aplikacji** (1.10) — `Notification` powstaje w chwili przejścia drzewa w stan pilny (`recompute_all`), a nie przy wysyłce digestu: §5.7 mówi „gdy wykryta zostanie potrzeba", czyli raz na epizod suszy. Odbiorcy jak przy mailach — opiekun i koordynatorzy miejscowości; drzewo bez opiekuna trafia wyłącznie do koordynatorów. Limit 1 e-mail/dzień **nie** obowiązuje listy w aplikacji. Ekran `/powiadomienia` wg UI doc §8.8, plakietka nieprzeczytanych w nawigacji (jedno zapytanie na żądanie, zero dla gościa).
- [x] **Rola koordynatora** (1.10) — `CoordinatorArea` (wiele miejscowości na osobę, miejscowość może mieć zastępcę), przegląd obszaru `/koordynator/` wg UI doc §8.9, przypisywanie i zwalnianie opiekunów w obszarze, digest obszaru zamiast globalnego i apel „📣 Poproś wolontariuszy o pomoc". Koordynator **nie jest** administratorem — progi suszy, konta i eksport CSV pozostają poza zasięgiem; macierz ról ma czwartą kolumnę i to ona tego pilnuje. Apel respektuje limit 1 e-mail/dzień (§5.3) i raportuje, do ilu osób dotarł.
- [x] **Zdjęcia drzew** (29.09) — model `TreePhoto` (historia zdjęć, nie jedno zdjęcie, wg 1A2), `trees/images.py` przekodowujące każdy upload do JPEG-a i usuwające przy tym **cały EXIF razem z GPS-em**, upload z karty drzewa i z `POST /api/trees/{id}/photos`, panel moderacji `/admin/zdjecia`. Widoczne **tylko dla zalogowanych** — do decyzji klienta (kwestia 8). Pliki w wolumenie `media`, docelowo S3: `STORAGES` i `MEDIA_ROOT` czytane z env, pliki podaje uwierzytelniony widok, więc przepięcie to zmiana konfiguracji, nie kodu.

- [x] **Materiały edukacyjne** (21.10) — publiczna podstrona `/materialy-edukacyjne` (app `education`, link „Materiały” w menu dla wszystkich): opis innowacji „Drzewo dla Pokoleń” i film instruktażowy o sadzeniu. Film przekodowany z 247 MB HEVC do MP4 H.264 540×960 (`+faststart`) w `static/video/` — serwuje go WhiteNoise z obsługą `Range`, więc działa w każdej przeglądarce i mieści się w CSP `'self'`. Do zrobienia: napisy `.vtt` (WCAG 1.2.2), gdy będzie transkrypcja. **28.10:** podstrona przemianowana na „Baza wiedzy” (`/baza-wiedzy`, stary adres bez przekierowania — 404) i uzupełniona o sekcję „Poradniki”: dwie infografiki (sadzenie, pielęgnacja po posadzeniu) z wersją tekstową w `<details>` (WCAG 1.1.1). Tego samego dnia teksty wprowadzające od mentora: strona ułożona w czterech sekcjach — „Poznaj gatunki drzew” (na razie tekst + „wkrótce”, opisy gatunków do zrobienia), sadzenie, pielęgnacja, „Filmy” — każdy tekst przed swoją grafiką/filmem. **30.11 (2.5.0):** trzy kolejne filmy od klienta w sekcji „Filmy” — wybór miejsca, sadzenie krok po kroku, pielęgnacja i dodanie drzewa do aplikacji (tytuły i opisy z PDF-u klienta). Lista w `education/films.py`, pliki w `static/video/` jak poprzednio; oryginały 4K HEVC (2,2 GB) przekodowane do 720p/25 kl/s H.264, bez metadanych kamery, każdy < 50 MB. Napisy wypalone w obraz, więc bez `.vtt`. Pierwszy, pionowy film (`sadzenie-drzewa.mp4`) usunięty — sekcja pokazuje tylko te trzy.
- [x] **Gatunki drzew w Bazie wiedzy** (29.10) — model `SpeciesGuide` (app `education`, tabela `species_guides`) powiązany 1:1 z katalogiem `TreeSpecies`; migracja wgrywa 8 opisów od mentora (dęby, lipa, klony, grab, brzoza, olsza) z infografiką, miniaturą i wersją tekstową (WCAG 1.1.1), a „Olsza czarna” dochodzi do katalogu rejestracji. Siatka kart w `/baza-wiedzy` → `/baza-wiedzy/gatunki/<slug>` z nawigacją poprzedni/następny; obrazy publiczne przez widok (`media/`, cache 1 dzień, `?v=` przy zmianie). Karta drzewa (QR) linkuje „Poznaj ten gatunek ›”, gdy gatunek ma opis. Edycja początkowo przez Django admin — od 30.10 w panelu (niżej).
- [x] **Gatunki w panelu** (30.10) — zakładka „Gatunki” w `/admin/gatunki`: lista (także ukryte), dodawanie, edycja, opublikuj/ukryj (bez usuwania, jak drzewa). Gatunek z katalogu albo wpisany ręcznie — wtedy trafia też do listy w rejestracji drzewa. Infografika i zdjęcie przechodzą przez `trees/images.process_upload` (zawsze JPEG, bez EXIF); zdjęcie przycinane środkiem do 400×500 (`fit`). Adres (`slug`) powstaje z nazwy z transliteracją „ł” i potem się nie zmienia. Podmieniony plik jest kasowany po zatwierdzeniu transakcji (`education/services.py`). W Django adminie obrazy tylko do odczytu. Bez JSON API — jak moderacja zdjęć; dopisać, jeśli ktoś będzie go potrzebował.
- [x] **Monitoring aktywności użytkowników** (4.11, po feedbacku Greenowacji do „Prototypu drugiego”) — app `activity`, tabela `activity_events`: logowania, nieudane logowania, wylogowania, nowe konta, podlania, rejestracje drzew, zdjęcia, objęcie i oddanie opieki oraz anonimowe otwarcia publicznej karty drzewa (skan QR). Logowania z sygnałów Django (obejmują stronę i API), interakcje z `trees/services.py` w tej samej transakcji — operacja odrzucona nie zostawia zdarzenia. **Bez IP i User-Agenta**; nieudane logowanie bez użytkownika i bez wpisanego tekstu. Zakładka „📈 Aktywność” (`/admin/aktywnosc`): kafelki 7/30 dni, wykres dzienny SVG, tabela osób; `GET /api/admin/activity`, `activity.csv`, kolumna „Ostatnie logowanie” na liście użytkowników. Retencja: `prune_activity` o 03:30, `ACTIVITY_RETENTION_DAYS` (domyślnie 365).
- [x] **Ochrona przed fikcyjnymi drzewami** (11.11) — dzienny limit rejestracji w `trees.services.register_tree` (`_check_registration_limit`): wolontariusz max `TREE_REGISTRATION_DAILY_LIMIT` (domyślnie 20) drzew w kroczącym oknie 24 h, liczone z tabeli `trees`, a nie licznikiem żądań — błąd formularza i pytanie o duplikat nie zużywają limitu. Sprawdzany przed duplikatem i Nominatimem, `force` go nie omija; koordynator i admin bez limitu. Strona: komunikat, API: 429. W panelu na stronie osoby „Zarchiwizuj wszystkie drzewa tej osoby” (`archive_trees_of`) z opcją dezaktywacji konta (domyślnie zaznaczona, nie dla własnego konta). **20.11, po review:** limit liczony pod blokadą wiersza użytkownika (`select_for_update`), więc równoległe żądania go nie obejdą; dezaktywacja kończy też opiekę tej osoby nad cudzymi drzewami (`end_care_of`), żeby nie blokowała ich innym; ujemny limit w env zatrzymuje start aplikacji (0 = awaryjne wyłączenie rejestracji wolontariuszy). Świadomie pominięte: weryfikacja e-maila i zatwierdzanie drzew nowych kont — patrz otwarta kwestia 9.
- [x] **Drzewa użytkownika w panelu** (4.11) — lista `/admin/uzytkownicy` z kolumnami „Zarejestrowane” i „Pod opieką”; strona osoby pokazuje drzewa pod opieką (status, od kiedy, ostatnie podlanie), drzewa przez nią zarejestrowane (także zarchiwizowane), wcześniejszą opiekę i podsumowanie aktywności. „Posadził” = `Tree.created_by` (konto, które dodało drzewo); `planted_by` to wolny tekst, więc tylko go wyświetlamy. Zapytania w `panel/selectors.user_trees()` i `users_with_tree_counts()`.

### Luki względem „Prototypu drugiego” (feedback Greenowacji, 4.11)
- [x] Monitoring aktywności (logowania, interakcje) — wyżej
- [x] **Grywalizacja** (4.11) — app `gamification`, strona `/osiagniecia` (w menu dla zalogowanych) i `GET /api/me/achievements`. Poziomy (🌰 Nasiono → 🌲 Dąb) z punktów, 10 odznak, ranking 30 dni. Liczone z tabel domenowych (podlania, drzewa, opieka, zdjęcia), **nie** z `activity_events` — dziennik jest czyszczony po roku, a poziom nie może spadać. Podlanie liczy się raz na drzewo dziennie (drzewo-dzień), więc wielokrotne klikanie nic nie daje. Zdobyte odznaki zapisane w `user_badges` (zostają na zawsze), przyznawane w transakcji akcji; toast „🏅 Nowa odznaka!” raz. Ranking: tylko zalogowani, tylko `display_name`, bez kont admina. Przy okazji toasty w `base.html` układają się w stos (wcześniej drugi komunikat zasłaniał pierwszy).
- [x] **Więcej odznak** (24.11, 2.4.0) — 34 odznaki w 6 grupach zamiast 10 (pierwszego dnia da się zdobyć ~4, potem coś nowego co 1–2 tygodnie). Pośrednie progi istniejących serii, regularność tygodniowa („Stały rytm”, „Cały sezon” maj–wrzesień), pory dnia (rano/wieczór), pomoc przy cudzych drzewach, gatunki i miejscowości, „Ratownik” — nowe pole `waterings.tree_status` (status przed podlaniem, NULL dla starszych wpisów). Odznaki działają wstecz; powyżej 3 naraz toast tylko je liczy. „Nowa!” przez 7 dni od `awarded_at` (`seen_at` steruje już tylko toastem). Opisy bez „drzewo-dni” — „Podlej drzewa N razy” + jedna linijka, że drzewo liczy się raz dziennie.
- [x] **Wersjonowanie** (5.11) — „APK” z feedbacku okazało się numerem wersji aplikacji. Wersja `X.Y.Z`, gdzie X to prototyp Greenowacji — obecny stan to **2.0.0** („Prototyp drugi”). Jedno źródło: `pyproject.toml`; `CHANGELOG.md` po polsku (z historią 1.0.0–1.2.0 odtworzoną z gita); numer w stopce, a w panelu karta „O aplikacji” z commitem, datą zbudowania i linkiem do strony „Co nowego” (`/admin/wersja`, czyta `CHANGELOG.md` z działającego obrazu, więc zawsze pasuje do wersji — bez zależności od GitHuba). CI taguje obraz numerem wersji i tworzy Release, gdy wersja jest nowa. Instrukcja: `README.md` → „Wydanie nowej wersji”.
- [x] **Kody QR gatunków** (7.11, prośba mentora; wersja 2.1.0) — naklejki na rozdawane sadzonki prowadzące do strony gatunku w Bazie wiedzy. `GET /baza-wiedzy/gatunki/<slug>/qr.png` (`?download=1` zapisuje plik) jest **publiczny**, jak strona, na którą prowadzi; kod zawiera tylko jej adres (`education.qr.species_page_url()`, bez parametrów śledzących), a obrazek powstaje przez `trees.qr.qr_png`. Strona gatunku ma sekcję „Kod QR tego gatunku” z przyciskiem pobierania. Arkusz A4 3×4 do druku (`/baza-wiedzy/gatunki/<slug>/naklejki`, `@media print`, przycisk drukowania w `static/js/print.js` — bez inline JS, CSP) widzą **koordynatorzy i administratorzy** (`coordinator_required`), bo to oni rozdają sadzonki. Leży w `education`, a nie w panelu, ponieważ koordynator nie ma dostępu do `/admin/*`; panel tylko linkuje. Ukryty gatunek → 404, bo naklejka do niedziałającej strony to zmarnowany druk. Obie ścieżki są w macierzy ról.
- [x] **Reset hasła** (23.11, wersja 2.3.0) — „Nie pamiętasz hasła?” na `/logowanie` → `/nie-pamietam-hasla` → e-mail → `/ustaw-haslo/<uid>/<token>`, plus `POST /api/auth/password-reset` i `…/confirm`. Wbudowany token Django (jednorazowy — zależy od hasza hasła i `last_login`), ważny 1 h (`PASSWORD_RESET_TIMEOUT`); token z adresu przenoszony do sesji, więc nie wycieka w `Referer`. Link budowany z `APP_BASE_URL`, nie z nagłówka `Host` (`accounts/services.py`). Ta sama odpowiedź bez względu na to, czy konto istnieje; limit 10/15 min na IP (wspólny dla strony i API) i 3/h na adres; mail poza `EmailLog`. Nieaktywne konta i konta bez hasła nie dostają linku. Zmiana hasła wylogowuje inne sesje.
- [ ] **Archiwizacja drzew osoby w API** — `POST /api/admin/users/{id}/archive-trees` (`IsAppAdmin`, ten sam `ArchiveUserTreesForm`), wiersz w macierzy ról. Odłożone z review 20.11: dziś nikt nie korzysta z API panelu dla tej akcji.
- [ ] **Filmy w panelu** — dziś jeden film jako plik statyczny; odłożone (decyzja 4.11), do ustalenia: linki YouTube czy upload MP4 na serwer

---

## Tempo
M1 zamknięty 30.09 (plan: 30.09), M2 zamknięty 25.09 (plan: 1–7.10) — jesteśmy przed harmonogramem. M3 zamknięty 29.09. Testów: 1376.

Wydania (szczegóły w `CHANGELOG.md`): **1.0.0** (25.09, MVP — „Prototyp pierwszy”), **1.1.0** (1.10, zdjęcia, koordynator, powiadomienia, CSV), **1.2.0** (30.10, Baza wiedzy, gatunki, automatyczny deploy), **2.0.0** (5.11, „Prototyp drugi” — grywalizacja, aktywność, wersjonowanie), **2.1.0** (7.11, kody QR gatunków na naklejki), **2.2.0** (11.11, limit rejestracji drzew, masowa archiwizacja), **2.2.1** (20.11, poprawki po review: blokada przy limicie, zwolnienie opieki przy dezaktywacji), **2.3.0** (23.11, reset hasła), **2.4.0** (24.11, więcej odznak).

## Otwarte kwestie (do mentora lub klienta)
1. **Frontend:** szablony Django sprawdzają się w praktyce (mapa, panel, widok mobilny). Warto to formalnie potwierdzić z mentorem i zamknąć temat.
2. **Hosting, domena, repozytorium** (repo mentora `pio3m/greeninnowacje` czy nowe?). Nadal nieustalone — **blokuje M4**, czyli wdrożenie produkcyjne, TLS i backupy. To dziś kwestia najpilniejsza.
3. **Brakuje „Dokumentu Architektonicznego v0.2”:** specyfikacja odwołuje się do niego (progi, sekcja 12 = Definition of Done), a lokalnie mamy tylko v0.1 (11 sekcji). Poszukać na Google Drive mentora.
4. **Prywatność (RODO):** według PDF-ów drzewa rosną w prywatnych ogrodach, a publiczna mapa pokazuje dokładne współrzędne. Czy w MVP mapa ma być publiczna z pełną dokładnością?
5. **MapTiler**: klucz deweloperski działa (Paweł, 24.09); konto produkcyjne ma być założone na organizację. **SMTP (Brevo)** — potrzebne na start M3, też na organizację.
6. ~~Nazwa marki w UI~~ — **rozstrzygnięte:** GREENowacje z paskiem finansowania UE (wersja 1.2.0).
7. **Gatunek a odmiana:** PDF 1A2 opisuje kartę drzewa jako „gatunek i odmiana” („Jabłoń – Ligol”, „Grusza – Konferencja”), a dokumenty kontraktowe (specyfikacja §3, architektoniczny, UI) mają jedno pole `species`. W MVP zostaje jedno pole, a dane demonstracyjne używają nazw z 1A2. Do potwierdzenia z mentorem, czy odmiana i związane z nią porady pielęgnacyjne wchodzą do MVP — jeśli tak, najtaniej jako `TreeSpecies.variety` w katalogu, przy `Tree.species` pozostającym tekstem (żaden widok, API ani eksport się nie zmienia). Przy okazji: katalog zasiany migracją `trees/0004` zawiera 10 gatunków parkowych z PoC i **ani jednej odmiany owocowej**, choć 1A2 mówi o drzewach owocowych w ogrodach — warto ustalić docelową listę do wyboru w formularzu.
8. **Publiczna widoczność zdjęć (RODO):** zdjęcia drzew są dziś widoczne wyłącznie dla zalogowanych, a publiczna karta QR pokazuje placeholder. UI doc §97 wymienia zdjęcie jako element karty, a karta jest publiczna — ale drzewa rosną w prywatnych ogrodach, więc zdjęcie pokazuje elewację domu i ludzi. Do decyzji klienta razem z kwestią nr 4 o dokładności współrzędnych. Zmiana na publiczne to zdjęcie `@login_required` z `trees.views.tree_photo` i dodanie zdjęć do `public_tree_card()`.
9. **Fikcyjne drzewa i pula kodów QR:** dziś drzewo rejestruje każde zalogowane konto (od 2.2.0 z limitem dziennym i masową archiwizacją w panelu). Najmocniejszą ochroną byłaby pula kodów QR drukowanych przed rejestracją (PDF-y 1A2/1A5/1A7, Etap 2): bez naklejki z sadzonki nie da się dodać drzewa. Czekamy na decyzję Greenowacji, czy tego potrzebują; do ustalenia: czy rejestracja bez kodu ma zostać, jedna naklejka (drzewo + gatunek) czy dwie, kto generuje i drukuje kody, co z drzewami zarejestrowanymi wcześniej. Bez puli kodów zostają: weryfikacja e-maila i zatwierdzanie drzew nowych kont przed pokazaniem na mapie.



## Weryfikacja
- Każdy kamień milowy kończy się wynikiem z listy powyżej, sprawdzonym ręcznie w przeglądarce (również na telefonie: GPS, QR) oraz zielonym CI.
- M1: `docker compose up` → `seed_demo` → przejście ścieżki QR → karta → logowanie → podlanie; testy statusu, PII i macierzy ról przechodzą.
- M4: `python manage.py check --deploy` bez ostrzeżeń, test przywrócenia backupu, CSV otwarty w Excelu z polskimi znakami.
