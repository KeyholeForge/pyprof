# 11a. Czytanka: I/O — sieć, dysk i granice profilera

Czytanka, nie ćwiczenie — bez zadań i kryteriów „done". Cel: zbudować mapę
pojęć zanim wejdziesz w ćwiczenia 12–14 (blok E: sieć/dysk) i **wiedzieć,
czego profiler próbkujący nie pokaże**, żeby w tym bloku sięgać po właściwe
narzędzie. Każde pojęcie w schemacie:

> **Definicja** → **Intuicja/analogia** → **Po co to** → **Częsta pomyłka**

Wracaj tu, gdy coś przestanie się spinać. Krótkie definicje są w `slownik.md`.
Zakłada znajomość on-CPU/off-CPU z `00-teoria.md` i ćwiczenia 11 (tryb wall
wybierany przy starcie procesu). Ta czytanka tłumaczy mechanizmy, nie wyniki:
liczby zmierzysz sam w ćwiczeniach 12–14. Analogie korzystają z kuchni z
`00-teoria.md` i `09a` (kucharz = wątek, nóż = GIL, jeden kucharz obsługujący
wiele zamówień = pętla zdarzeń); to intuicja, nie opis implementacji.

---

## Koszt nawiązania połączenia TCP a keep-alive/connection pooling

**Definicja.** Zanim dwa programy wymienią dane po TCP, wykonują
**trójstopniowy handshake** (SYN, SYN-ACK, ACK) — wymianę pakietów, która
ustanawia połączenie, zanim popłynie bajt właściwych danych. Kosztuje to klienta
około jednego RTT (round-trip time — czas, w którym pakiet dociera na drugą
stronę i wraca), zanim może wysłać żądanie. Przy HTTPS dochodzi handshake TLS:
jeszcze jedna podróż w obie strony przy TLS 1.3, dwie przy TLS 1.2 (wznowienie
sesji może to skrócić). Na loopbacku RTT jest bliskie zera, więc tam nowe
połączenie kosztuje głównie pracę procesora, nie czas przelotu. **Keep-alive**
(połączenia trwałe, domyślne w HTTP/1.1) oznacza, że połączenie po odpowiedzi
**nie jest zamykane** i obsługuje kolejne żądania do tego samego hosta.
**Connection pooling** to zarządzanie taką pulą otwartych połączeń po stronie
klienta (w `httpx` robi to obiekt `AsyncClient`). Pula ma limity i zamyka
połączenia, które zbyt długo stoją bezczynnie.

**Intuicja.** Połączenie to linia telefoniczna do dostawcy. Nawiązanie go to
wybranie numeru i przywitanie, zanim padnie pierwsze zamówienie — to handshake,
a im dalej dostawca, tym dłużej to trwa (RTT). Keep-alive to nierozłączanie się:
kolejne zamówienie idzie tą samą linią. Pula to kilka telefonów na ścianie z
wciąż otwartymi liniami, gotowych na następną rozmowę; linię, na której zbyt
długo panuje cisza, ktoś rozłącza. Nowy `httpx.AsyncClient()` na każde żądanie
to kupowanie nowego aparatu na każdy telefon: płacisz za sam aparat (praca
procesora: budowa klienta) i znowu wybierasz numer (nowy handshake). A dostawca,
który rozłącza się po każdym zamówieniu, każe Ci wybierać numer od nowa, nawet
gdy telefon wisi na ścianie: keep-alive wymaga obu stron.

**Po co to.** To mechanizm wady W3a w `app/fetch.py::fetch_one`: funkcja
tworzy **nowego** `httpx.AsyncClient()` przy każdym wywołaniu, więc pula nie
ma szansy niczego reużyć. W ćwiczeniu 12 policzysz połączenia i zmierzysz czas
żądania oraz CPU na żądanie przed naprawą i po niej. Część tego kosztu CPU to
**budowa klienta**: `httpx.AsyncClient()` tworzy kontekst SSL, nawet gdy łączysz
się po zwykłym HTTP.

Co to znaczy dla diagnozy: **w profilu CPU ramki konstruktora zajmują tylko
mały udział próbek** (`create_default_context`, `AsyncClient.__init__`), bo
reszta kosztu to *czekanie* na sieć — a to nie jest praca procesora. W
profilu wall konstruktor jest szerszy, ale i tak otoczony bezczynnym
oczekiwaniem. Dlatego **rozstrzygającym sygnałem jest liczba połączeń**
(`/nginx_status` po stronie serwera, `lsof` po stronie klienta, hak `trace`
w `httpx`), a w drugiej kolejności czas żądania i CPU na żądanie — nie szeroka
ramka `connect` we flamegrafie.

**Częsta pomyłka.** „`async with httpx.AsyncClient() as client:` to
standardowy, bezpieczny wzorzec — jest w dokumentacji." To poprawny wzorzec dla
krótkiego skryptu z jednym żądaniem. W długożyjącej aplikacji serwerowej (każde
żądanie HTTP wchodzi w tę funkcję od nowa) klient powinien powstać **raz** (np.
w `lifespan`) i być reużywany. Druga pułapka: „skoro keep-alive, to każde
połączenie zostaje" — pula reużywa połączenia tylko, jeśli serwer ich nie
zamyka (`python -m http.server` domyślnie mówi HTTP/1.0 i zamyka połączenie po
każdej odpowiedzi; dlatego `origin` w tym kursie to nginx).

---

## Fan-out sekwencyjny vs równoległy

**Definicja.** **Fan-out** to sytuacja, w której jedno żądanie inicjuje wiele
niezależnych operacji I/O (tu: pobranie wielu URL-i). **Sekwencyjny** fan-out
wykonuje je jedna po drugiej — czas ≈ suma czasów. **Równoległy** (w `asyncio`:
`asyncio.gather(*korutyny)`) uruchamia wszystkie naraz i czeka na komplet —
czas ≈ czas najwolniejszej operacji. To model dla niezależnych operacji bez
wspólnego wąskiego gardła: `gather` nakłada na siebie *czekanie* na jednym
wątku, nie wykonuje równolegle pracy CPU, a limity puli połączeń i serwera też
ograniczają, ile operacji naprawdę biegnie naraz. Żeby nie zalać serwera
docelowego ani własnych zasobów, równoległość łączy się z limitem
współbieżności (`asyncio.Semaphore(N)`).

**Intuicja.** Sekwencyjnie: kucharz dzwoni do pierwszego dostawcy, a to
zamówienie czeka na tę dostawę, zanim padnie następny telefon. Kucharz nie
stoi bezczynnie — w tym czasie zajmuje się innymi zamówieniami — ale to jedno
zamówienie zbiera wszystkie oczekiwania po kolei. Równolegle: kucharz składa
wszystkie zamówienia naraz, kilkoma liniami, a zamówienie jest gotowe, gdy
przyjedzie ostatnia dostawa. Równoległe rozmowy potrzebują kilku linii
jednocześnie: w HTTP/1.1 każde aktywne żądanie zajmuje własną linię, a pula bierze wolną albo otwiera nową. Liczba
telefonów na ścianie (limit puli) i liczba jednoczesnych rozmów, na które
pozwalasz sobie sam (`Semaphore`), to dwa osobne limity.

**Po co to.** To mechanizm wady W3b w `fetch_batch`. W ćwiczeniu 13 zmierzysz
paczkę URL-i w trzech stanach: z obiema wadami, po naprawie samego klienta i po
dodaniu `gather`. Zauważ dwie rzeczy. Po pierwsze, **równoległość opłaca się
tylko, gdy jest na co czekać**: przy origin bez opóźnienia (RTT ≈ 0) `gather`
ma niewiele do skrócenia.
Po drugie, tej wady **nie zobaczysz jako szerokiej ramki w profilu** — czas
żądania składa się z wielu następujących po sobie `await`, a zawieszonej
korutyny nie ma na stosie żadnego wątku (sekcja poniżej). Dowodzisz jej czasem: latencją żądania
i hakiem `trace` w `httpx`, który pokazuje, że żądania startują *jedno po
drugim*, każde po poprzedniej odpowiedzi, a po naprawie *prawie jednocześnie*.

**Częsta pomyłka.** „`asyncio.gather` bez ograniczeń jest zawsze lepsze."
Nieograniczony fan-out na tysiącach URL-i może przeciążyć serwer docelowy i
wyczerpać własne zasoby (np. deskryptory plików, gdy każde żądanie otwiera
własne połączenie); w praktyce łączy się go z `Semaphore`. Wspólny klient `httpx`
też sam się ogranicza: domyślnie najwyżej 100 połączeń w puli (`httpx.Limits`),
a żądanie, które czeka na wolne połączenie dłużej niż limit czasu puli
(domyślnie 5 s), kończy się błędem `PoolTimeout`. Powyżej tego limitu czas nie
jest już czasem najwolniejszej operacji.

---

## Bufory zapisu na dysk i koszt fsync

**Definicja.** `f.write()` na obiekcie pliku Pythona najpierw wypełnia bufor
tego obiektu w Twoim procesie. `f.flush()` przekazuje ten bufor systemowi
operacyjnemu, który trzyma go w **page cache** w RAM i zapisze na nośnik
później, hurtowo; nie musi więc jeszcze być na dysku. `os.fsync(fd)` prosi
system o
przepchnięcie danych pliku na urządzenie i **blokuje wywołujący wątek**, dopóki
system nie zgłosi końca. To podstawa trwałości (dane powinny przetrwać awarię
albo utratę zasilania) kosztem opóźnienia. Jak mocna jest ta gwarancja, zależy
od systemu i dysku (fakt 2 niżej).

Dwa fakty, o których łatwo zapomnieć. (1) **`fsync` zwalnia GIL** na czas
oczekiwania, więc w trybie cpu (`oncpu=True, gil_only=True`, ćwiczenie 1) wątek
stojący w `fsync` jest *niewidoczny*: ani nie trzyma GIL, ani nie liczy. Widać
go dopiero w trybie wall. `pyroscope-io` 1.4.0 nie zapisuje ramek natywnych,
więc ten czas trafia do funkcji Pythona, która wywołała `fsync`. (2) **Na macOS
`fsync()` nie opróżnia sprzętowego cache dysku** — robi to dopiero
`fcntl(fd, F_FULLFSYNC)` (pythonowe `os.fsync` woła zwykłe `fsync()`). Zwykły
`fsync` jest tam więc zwykle dużo tańszy niż pełne opróżnienie, a ta sama wada
może kosztować na macOS dużo mniej niż na Linuksie, którego `fsync` czeka na
dysk. Rzeczywisty koszt zależy od systemu, systemu plików i dysku.

**Intuicja.** Kucharz najpierw odkłada gotowe pudełka na własną tacę
(`f.write()`: bufor w Twoim procesie). `f.flush()` to zaniesienie tacy na blat
przy drzwiach magazynu: magazynier (system operacyjny) przejął towar i zaniesie
go na półki później, hurtowo, ale towar jeszcze nie leży na półce (page cache).
`os.fsync` to wezwanie magazyniera i czekanie przy drzwiach, aż potwierdzi, że
towar leży na półce. Czekając, kucharz odkłada nóż (GIL jest zwolniony), więc
inni kucharze mogą kroić — ale ten kucharz nie przyjmuje zamówień. `fsync` po
każdym kawałku to wzywanie magazyniera po każdym pudełku.

**Po co to.** To mechanizm wady W4 w `app/storage.py::save_bytes`: zapis kawałkami
po 8 KB z `flush()` + `fsync()` po każdym. Każdy kawałek 8 KB to jeden `fsync`,
więc duży plik to setki takich wywołań, a mały tylko kilka: wada rośnie z liczbą
kawałków. Zmierzysz ją w ćwiczeniu 14. W profilu czekanie w `fsync` widać tylko
w trybie wall (fakt 1 wyżej); w ćwiczeniu 14 porównasz oba tryby.

Najważniejsze spięcie z ćwiczeniem 11: `upload_image` jest `async def`, a
`save_bytes` jest synchroniczne i biegnie wprost na wątku pętli — więc **każdy
`fsync` zamraża pętlę zdarzeń** (to trzeci, po `sleep` i CPU-bound, rodzaj
blokady): kucharz, który stoi przy drzwiach magazynu, to ten, który przyjmuje i
wydaje wszystkie zamówienia. Przy równoległych uploadach rośnie latencja
`/health` i spada przepustowość; ćwiczenie 14 mierzy oba przed naprawą i po niej.

**Częsta pomyłka.** „Bez `fsync` dane nie są bezpieczne, więc wołajmy go po
każdym kawałku." Dla całego pliku, który jest przydatny dopiero kompletny,
synchronizacja po każdym kawałku nie daje użytecznego punktu odzyskania (niekompletny plik i tak jest niekompletny), a mnoży koszt.
Opróżnij bufor na końcu i użyj operacji synchronizacji, której wymaga Twój system (na macOS: fakt 2 powyżej).

---

## Granice profilera próbkującego: czego nie pokaże nawet tryb wall

**Definicja.** Profiler w tym kursie (`pyroscope-io`, domyślnie 100 Hz) co 10 ms
odczytuje stos każdego wątku: „jaki masz teraz stos?" (w trybie cpu zostawia
potem tylko wątki, które są na procesorze i trzymają GIL). Wszystko, co wie, to
**stosy wątków**. Z tego wynikają trzy granice:

1. **Zawieszonej korutyny nie ma na stosie żadnego wątku.** Gdy `await client.get(...)`
   czeka na sieć, korutyna jest tylko obiektem w pamięci, który zachowuje własną ramkę; wątek pętli idzie obsługiwać
   inne zadania albo stoi w `select()`. Czekanie na `await` **nie istnieje** w
   żadnym profilu stosowym — ani cpu, ani wall. Najwyżej zobaczysz wątek pętli
   stojący w `select()`. Jeśli `await` czeka na pracę przekazaną innemu wątkowi
   (`asyncio.to_thread`, `run_in_executor`), stos tamtego wątku może trafić do
   próbek; na stosie wątku nie ma samej zawieszonej korutyny. Wall pokazuje za to
   *blokujące* wywołania wykonywane **na wątku pętli** (`time.sleep` w
   `async def`, zapis z `fsync`, długa pętla CPU), bo wtedy wątek faktycznie
   stoi w tej funkcji.
2. **Tagi są per wątek.** `tag_wrapper` ustawia tag na **wątku**. Endpointy `def`
   (miniatury, filtry, raporty) działają w wątkach puli, po jednym żądaniu
   naraz na wątek, więc tag oznacza próbki tego wątku w czasie, gdy biegnie
   otagowany blok, choć niekoniecznie wszystko, co kosztuje żądanie. Handlery
   `async def` (upload, fetch, fetch-batch) dzielą jeden wątek pętli, więc tagi
   współbieżnych żądań się mieszają: gdy tag jednego żądania jest ustawiony,
   próbki wątku pętli z pracy innych żądań i z jego czekania w `select()`
   (`KqueueSelector.select` na macOS, `EpollSelector.select` na Linuksie) też
   trafiają pod ten tag.
3. **Bezczynne wątki też są próbkowane (wall).** Wątki puli czekające na zadanie
   (`Condition.wait`) i pętla w `select()` mogą stanowić dużą część próbek
   całego serwisu w trybie wall (ile, zależy od liczby wątków puli i od ruchu).
   To nie obciążenie, tylko tło. Gdy wątek obsługuje jedno żądanie naraz,
   filtruj po `endpoint`; na wspólnej pętli szukaj po nazwie funkcji.

**Intuicja.** Profiler to fotograf, który co 10 ms robi zdjęcie kuchni i notuje,
co robi każda *osoba* (stos każdego wątku). W trybie wall notuje wszystkich:
także pomocników, którzy siedzą na zapleczu i czekają na pracę
(`Condition.wait`), i kucharza przy okienku, który czeka na minutnik albo nowe
zamówienie (`select()`); w trybie cpu tylko kucharza z nożem. Kucharz stojący
przy drzwiach magazynu (`fsync`) albo przed piekarnikiem (`time.sleep`) to
osoba, więc jest na zdjęciach trybu wall. Zamówienie czekające na dostawę to
kartka wisząca na szynie: jest w kuchni, ale nie jest osobą, więc nie ma jej w
notatkach. Jeśli kucharz zleci zadanie pomocnikowi (`asyncio.to_thread`),
pomocnik jest na zdjęciach trybu wall (a na zdjęciach trybu cpu tylko wtedy,
gdy trzyma nóż). A tag to kartka przypięta do fartucha kucharza, nie
do dania: kucharz obsługujący wiele zamówień nosi ją także wtedy, gdy zajmuje
się pozostałymi.

**Po co to.** Rozstrzyga, **czym mierzyć**. To, co zajmuje wątek
(sleep, CPU, fsync) — profil wall; przy obliczeniach także profil cpu. Czekanie na `await` (sieć, W3) — **czas**:

| pytanie | narzędzie | uwaga |
|---|---|---|
| ile trwa żądanie? | latencja loadgenu, `curl -w '%{time_total}'` | najtańszy pomiar |
| czy pętla jest zablokowana? | `GET /health` równolegle do ruchu | czujnik pętli: trywialny endpoint, który w zdrowej aplikacji odpowiada w ms |
| czy czekanie jest sekwencyjne czy równoległe? | hak `extensions={"trace": ...}` w `httpx` (przy `AsyncClient` callback `async def`) | pokazuje kolejność zdarzeń (`connection.connect_tcp.started`, `http11.send_request_headers.started`) |
| ile połączeń? | `/nginx_status` (serwer), `lsof -iTCP:8041` (klient) | liczba, nie czas (`accepts` liczy wszystkie połączenia od startu, `lsof` tylko te otwarte teraz) |
| co robi CPU? | profil cpu | tu ślad konstruktora jest mały |

Narzędzie `python -m asyncio pstree <PID>` (oraz `ps <PID>`, 3.14+) wypisuje
drzewo zadań asyncio innego procesu ze stosem korutyny każdego z nich — tego
profil próbkujący nie ma (wewnątrz procesu taki graf wywołań wypisuje
`asyncio.print_call_graph()`). Czyta pamięć innego procesu tak jak `py-spy`,
więc na macOS wymaga `sudo`: bez niego, na 3.14.10, kończy się błędem
„insufficient permissions" (ćwiczenie 11, ★ Bonus).

**Częsta pomyłka.** „W trybie wall zobaczę wszystko, co spowalnia żądanie." Nie —
zobaczysz to, co *stoi na wątku*. Wolne żądanie bez żadnej szerokiej ramki w
profilu wall to nie dowód, że „nic się nie dzieje", tylko wskazówka, że czekasz:
na `await` albo w kolejce po wolny wątek lub połączenie. Weź stoper.

---

## Jak to się łączy (mapa)

```
nowe połączenie TCP (+TLS) ─ kosztowne, per połączenie
   └─ W3a: httpx.AsyncClient() per żądanie (ćw. 12)
        dowód: liczba połączeń (nginx_status, hak trace), czas, CPU/żądanie
        naprawa: JEDEN wspólny klient na cały czas życia aplikacji

fan-out: sekwencyjny (suma) vs równoległy (najwolniejszy)
   └─ W3b: pętla for w fetch_batch (ćw. 13)
        dowód: czas żądania + kolejność zdarzeń trace (NIE ramka w profilu)
        naprawa: asyncio.gather (+ Semaphore)

zapis: bufor OS (tani) vs fsync (blokuje wątek, zwalnia GIL)
   └─ W4: fsync po każdym kawałku (ćw. 14)
        dowód: czas + profil wall (tryb cpu nie widzi czekania w fsync)
        w async def: blokuje pętlę → /health rośnie (spięcie z ćw. 11)

profil próbkujący widzi STOSY WĄTKÓW:
   blokada na wątku pętli (sleep, CPU, fsync) → tak (wall)
   zawieszona korutyna (await)                → nie → mierz czas
   tagi w async def                           → per wątek, mieszają się
```

Teraz przejdź do `12.md` (ćwiczenie: liczba połączeń i naprawa W3a).

---
