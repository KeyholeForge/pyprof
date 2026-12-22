# 09a. Czytanka: współbieżność — GIL, wątki, asyncio

Czytanka, nie ćwiczenie — bez zadań i kryteriów „done". Cel: zbudować mapę
pojęć zanim wejdziesz w ćwiczenia 10-11 (blok D: GIL/asyncio). Każde pojęcie
w schemacie:

> **Definicja** → **Intuicja/analogia** → **Po co to** → **Częsta pomyłka**

Wracaj tu, gdy coś przestanie się spinać. Krótkie definicje są w `slownik.md`.
Zakłada znajomość GIL z `00-teoria.md` — tu pogłębiamy pod kątem
`threading`, `ProcessPoolExecutor` i `asyncio`.

---

## `threading` a GIL: dlaczego nie przyspiesza CPU-bound w czystym Pythonie

**Definicja.** Moduł `threading` w CPythonie tworzy prawdziwe wątki systemu
operacyjnego, ale w zwykłym buildzie z GIL wykonanie bytecode Pythona przez
te wątki jest serializowane — w danej chwili tylko JEDEN wątek interpretera
trzyma GIL i wykonuje instrukcje Pythona. Właściciel GIL zmienia się na dwa
sposoby. Wątek sam zwalnia GIL przy operacjach blokujących na poziomie C,
takich jak odczyt z gniazda sieciowego, odczyt pliku, `time.sleep()`, a kod
natywny może go zwolnić także w trakcie liczenia. Albo wątek, który czeka na
GIL przez interwał przełączania (`sys.getswitchinterval()`, domyślnie 5 ms;
liczy się czas, nie liczba instrukcji bytecode), prosi o niego, a właściciel
oddaje go przy najbliższym sprawdzeniu; gdy nikt nie czeka, przełączenia nie
ma. Dla kodu **CPU-bound w czystym Pythonie** (obliczenia w pętlach Pythona)
wątek sam nie zwalnia GIL w trakcie liczenia — oddaje go dopiero na prośbę
innego wątku — więc N wątków liczących jednocześnie przeplata się krótkimi
odcinkami, z dodatkowym narzutem przełączania GIL między nimi (może być NAWET
WOLNIEJSZE niż jeden wątek). Dla kodu **I/O-bound** wątek zwalnia GIL na czas
oczekiwania na operację blokującą — w tym czasie INNY wątek może przejąć GIL i
pracować, co daje realne przyspieszenie w sensie przepustowości (throughput),
mimo że wciąż tylko jeden wątek na raz wykonuje bytecode.

**Intuicja.** Wracamy do kuchni z `00-teoria.md`: nóż to GIL, każdy kucharz to
wątek. Kroić (wykonywać bytecode Pythona) może tylko kucharz z nożem. Jeśli
wszyscy tylko kroją, więcej kucharzy nie kroi szybciej — zmieniają się przy
jednym nożu, a przekazanie noża zajmuje chwilę. Kucharz, który czeka na nóż,
po krótkiej chwili (interwał przełączania) prosi o niego, a ten, kto go
trzyma, oddaje go przy najbliższej okazji. Jeśli część pracy to czekanie na
piekarnik (I/O, `sleep`), więcej kucharzy pomaga: kto wstawia danie do
piekarnika, odkłada nóż, a w tym czasie kroi ktoś inny. Część pracy w ogóle
nie wymaga noża (kod natywny, który zwalnia GIL) i może trwać, gdy ktoś inny
kroi.

**Po co to.** To tłumaczy wadę W5 (ćwiczenie 10, `solutions/gil_demo.py`):
obliczenia w czystym Pythonie rozłożone na wątki nie przyspieszają.
`py-spy dump` oznacza wątek trzymający GIL jako `active+gil`;
`py-spy top --gil --pid <PID>` (opcja podpolecenia) zostawia tylko wątki
trzymające GIL, więc pokazuje, kto go trzyma, a nie jak długo czekają
pozostałe. Throughput nie rośnie z liczbą wątków, nawet przy wielu wolnych
rdzeniach. Obejściem dla CPU-bound w czystym Pythonie jest
`concurrent.futures.ProcessPoolExecutor` (patrz niżej) — osobne PROCESY, każdy
z własnym interpreterem i własnym GIL, które mogą wykonywać się równolegle na
różnych rdzeniach. Kod natywny to inny przypadek: Pillow zwalnia GIL w części
swojej pracy (ćwiczenia 1 i 5), więc tam wątki mogą pomóc.

**Częsta pomyłka.** „Mój kod z `threading` jest wolniejszy niż wersja
jednowątkowa, więc `threading` w Pythonie jest zepsuty/bezużyteczny."
`threading` działa dobrze i daje realne przyspieszenie dla zadań I/O-bound
(sieć, dysk, oczekiwanie) i dla kodu natywnego, który zwalnia GIL — nie dla
CPU-bound w czystym Pythonie. Dla CPU-bound w czystym Pythonie dodatkowy
narzut przełączania GIL między wątkami (context switching) bez żadnej
korzyści z równoległości może faktycznie SPOWOLNIĆ kod względem wersji
jednowątkowej — to nie jest błąd, to oczekiwana konsekwencja tego, jak działa
GIL.

**Python bez GIL.** CPython 3.14 ma też oficjalnie wspierany build
free-threaded (`python3.14t`; `sysconfig.get_config_var("Py_GIL_DISABLED")`
wynosi `1`). W nim wątki w czystym Pythonie mogą liczyć równolegle na kilku
rdzeniach (ćwiczenie 10 ma do tego krok opcjonalny), ale GIL może wrócić w
trakcie działania (`sys._is_gil_enabled()` to pokazuje; rozszerzenie, które
nie jest oznaczone jako bezpieczne bez GIL, może go z powrotem włączyć), kod
jednowątkowy działa nieco wolniej, a część narzędzi jeszcze go nie obsługuje
— `pyroscope-io` 1.4.0 nie ma dla niego koła (wheel) — więc kurs używa
zwykłego buildu z GIL. Zmierz własne zadanie w obu buildach: nie każdy
program przyspieszy. W kuchni: każdy kucharz dostaje własny nóż, ale
spiżarnię nadal mają wspólną, a niektóre urządzenia działają tylko według
starej zasady jednego noża.

---

## `ProcessPoolExecutor` jako obejście dla CPU-bound w czystym Pythonie

**Definicja.** `concurrent.futures.ProcessPoolExecutor` uruchamia zadania w
osobnych PROCESACH systemu operacyjnego (nie wątkach) — każdy proces ma
własny interpreter CPython z własnym, niezależnym GIL i własną, odseparowaną
przestrzenią pamięci. Procesy mogą wykonywać się równolegle na różnych
rdzeniach procesora (o ile rdzenie są wolne), bo nie dzielą tego samego GIL.
Koszt: dane wejściowe (argumenty funkcji) i wynik muszą być
**zserializowane** (domyślnie przez `pickle`) i przesłane między procesem
głównym a procesem roboczym przez IPC (inter-process communication) — to
kosztuje czas i dodatkową pamięć (kopiowanie danych, nie współdzielenie).
Sposób startu procesu roboczego zależy od platformy: w Pythonie 3.14 domyślna
metoda startu to `spawn` na macOS i Windows oraz `forkserver` na Linuksie; w
obu przypadkach proces roboczy importuje Twój moduł główny od nowa, więc kod
najwyższego poziomu skryptu należy umieścić pod `if __name__ == "__main__":`.
Procesy robocze nie widzą obiektów procesu głównego ani ich późniejszych
zmian; domyślnie jedyna komunikacja to to, co jawnie prześlesz jako argument
albo wynik.

**Intuicja.** Proces to osobna kuchnia z własnym nożem i własną spiżarnią.
Kilka kuchni naprawdę może kroić jednocześnie — o ile wszystkie mają gdzie
pracować naraz (wolne rdzenie CPU). Otwarcie kuchni trwa, więc otwierasz je
raz i dajesz im pracę. Składniki same nie przechodzą: trzeba je zapakować,
przewieźć i rozpakować (pickle + IPC), a gotowe danie wraca tą samą drogą.
Pakowanie robi kopię: oryginał zostaje w pierwszej kuchni, a nikt w drugiej
kuchni nie widzi, co leży w spiżarni pierwszej. Przy maleńkim daniu pakowanie
i przewożenie może trwać dłużej niż gotowanie.

**Po co to.** Dla pracy CPU-bound w czystym Pythonie (jak naiwna pętla sepii
albo liczenie liczb pierwszych w ćwiczeniu 10) `ProcessPoolExecutor` to
narzędzie do faktycznego wykorzystania wielu rdzeni — w przeciwieństwie do
`threading`, które dla tego samego zadania nie daje korzyści (patrz wyżej). W
ćwiczeniu 10 porównujesz trzy tryby tego samego zadania: sekwencyjnie, w 4
wątkach i w 4 procesach, i dla każdego odczytujesz z `time` wartości `real`
oraz `user + sys`. Czas CPU wersji równoległych jest zbliżony (procesy
dokładają swój start i IPC) — praca jest ta sama, zmienia się tylko jej
rozłożenie na rdzenie. Trzeba jednak liczyć się z kosztem: dla MAŁYCH zadań
(np. filtrowanie małego obrazu) koszt serializacji i IPC na każde zadanie (a
przy puli tworzonej na jedno wywołanie także start procesów roboczych) może
przewyższyć zysk — `ProcessPoolExecutor` opłaca się, gdy każde zadanie niesie
dość pracy w stosunku do przesyłanych danych; wiele drobnych wywołań można
łączyć w paczki (`chunksize` w `map`).

**Częsta pomyłka.** „`ProcessPoolExecutor` to uniwersalny zamiennik
`ThreadPoolExecutor`, zawsze bezpieczny do podmiany 1:1." Nie — bo dane
przekazywane do/z procesu roboczego muszą być **serializowalne przez
pickle** (nie każdy obiekt Pythona da się spiklować — np. otwarte uchwyty
plików, blokady, `httpx.Client`, niektóre closures), a sam koszt serializacji
dla dużych struktur (np. surowe bajty obrazu przekazywane tam i z powrotem) może
być nietrywialny. W profilu widać go jako czas w serializacji
`multiprocessing` (`reduction.py`) oraz w wysyłaniu i odbieraniu przez
kolejki i potoki (`queues.py`, `connection.py`), często na wątku pomocniczym
puli, a nie na wątku, który wywołał `map`. Podmiana wymaga świadomej decyzji
o granicy procesu, nie mechanicznej zamiany nazwy klasy.

---

## Event loop asyncio: jeden wątek, wiele zadań

**Definicja.** `asyncio` implementuje współbieżność INACZEJ niż `threading` —
zamiast wielu wątków systemowych korutyny aplikacji (typowo) działają w
JEDNYM wątku, z **event loopem** (pętlą zdarzeń), który zarządza wieloma
**coroutine'ami** (`async def`). Coroutine oddaje kontrolę z powrotem do
event loopa przy `await`, który faktycznie się zawiesza (np. czekając na
gniazdo albo timer); `await` na czymś, co kończy się bez zawieszenia, niczego
nie oddaje. Wtedy event loop może przełączyć się na obsługę innego zadania
(np. innego requestu HTTP), które jest gotowe do dalszego wykonania (np. bo
jego operacja I/O się zakończyła). To jest **wielozadaniowość kooperacyjna**,
nie wywłaszczająca (preemptive) jak w `threading` — coroutine MUSI sama oddać
kontrolę przez taki `await`, event loop nie może jej przerwać w dowolnym
momencie. W FastAPI endpointy `def` nie działają na pętli: trafiają do puli
wątków, a handlery `async def` działają w samym wątku pętli.

**Intuicja.** Pętla zdarzeń to jeden kucharz i wiele zamówień. Kucharz
wstawia danie do piekarnika, nastawia minutnik (`await`) i bierze następne
zamówienie; gdy minutnik dzwoni (operacja gotowa), wraca do tego dania. To
działa tylko wtedy, gdy kucharz naprawdę odchodzi. Kucharz, który stoi przy
piekarniku (`time.sleep`, synchroniczne wywołanie sieciowe) albo bez przerwy
kroi jedno zamówienie (długa pętla CPU), wstrzymuje wszystkie inne
zamówienia, nawet te szybkie. Napis „async" na karcie przepisu niczego nie
zmienia, jeśli kucharz i tak stoi przy piekarniku. W FastAPI endpointy `def`
trafiają do kucharzy pomocniczych na zapleczu (pula wątków), ale każde
zamówienie i tak przyjmuje i wydaje ten jeden kucharz.

**Po co to.** To bezpośrednio tłumaczy wadę W6 (sync-w-async, ćwiczenie 11):
jeśli w handlerze `async def` (np. w `app/main.py`) wywołasz coś BLOKUJĄCEGO
synchronicznie — czy to naiwną pętlę CPU trwającą kilkaset milisekund, czy
synchroniczne wywołanie sieciowe (np. `requests.get()` zamiast `httpx.AsyncClient`
z `await`) — TA operacja nie oddaje kontroli do event loopa. Event loop jest
JEDNOWĄTKOWY, więc dopóki blokujące wywołanie trwa, event loop tego
jednoprocesowego serwera NIE MOŻE obsłużyć ŻADNEGO innego requestu — nie
tylko bieżącego, WSZYSTKICH innych, które akurat czekają w kolejce, także
endpointów `def`, bo pętla musi przyjąć ich żądania i odesłać odpowiedzi. To
różni się od `threading`, gdzie wątek zablokowany na I/O zwalnia GIL i (o ile
pula ma wolne wątki) nie zatrzymuje pozostałych wątków. Objaw jest globalny:
opóźnienie WSZYSTKICH endpointów rośnie naraz, nie tylko tego z blokadą.
Ćwiczenie 11 pozwala to zmierzyć na serwisie kursu trywialnym endpointem
`/health`. W profilu widać to inaczej niż w latencji, i zależy od trybu:
blokująca pętla CPU to praca na procesorze, więc jest widoczna w obu
trybach, a wątek śpiący w `time.sleep` nie wykonuje obliczeń, więc preset cpu
nie ma (prawie) czego zliczać, a zachowuje go tylko preset wall.

**Częsta pomyłka.** „Skoro funkcja jest zadeklarowana jako `async def`,
automatycznie jest nieblokująca." Nie — `async def` samo z siebie nic nie
gwarantuje. Jeśli WEWNĄTRZ takiej funkcji wywołasz kod synchroniczny i
blokujący (bez `await` na operacji I/O faktycznie zaimplementowanej
asynchronicznie) albo uruchomisz długie obliczenia, event loop nie ma jak się
„wcisnąć" i obsłużyć czegoś innego — funkcja jest technicznie coroutine, ale
zachowuje się jak zwykła blokująca funkcja z punktu widzenia reszty
aplikacji. Bezpieczeństwo asynchroniczności wymaga, żeby każda blokująca
operacja w środku — I/O albo długie obliczenia — albo była wywoływana przez
`await` na asynchronicznym odpowiedniku (np. `httpx.AsyncClient.get`, nie
`requests.get`), albo została przeniesiona poza wątek pętli.

---

## Liczymy czy czekamy? — decyzja przed wyborem narzędzia

**Definicja.** Zanim dobierzesz sposób przyspieszenia, ustal, na co żądanie
spędza czas: na **liczeniu** (CPU) czy na **czekaniu** (sieć, dysk, `sleep`, lock).
Najtańszy test: porównaj czas zegarowy z czasem CPU w tym samym zakresie
(`time`: `real` vs `user + sys`; dla procesu serwera: `ps -o cputime` przed i
po serii żądań, podzielone przez liczbę żądań — to zgrubna wartość na
żądanie: obejmuje wątki tła, np. profilera, a na Linuksie `ps` pokazuje pełne
sekundy, więc seria musi być dość długa). Czas CPU sumuje się po wątkach i
procesach. Niski czas CPU wskazuje na czekanie, ale nie mówi, na co.

**Intuicja.** Weź dwa stopery. Jeden chodzi tylko wtedy, gdy trwa praca —
krojenie albo praca maszyny (czas CPU), drugi od zamówienia do gotowego dania
(czas zegarowy). Jeśli stoper pracy nadąża za stoperem zamówienia, kucharze
pracują: potrzebna jest druga kuchnia, lepsza technika albo maszyna, która
nie potrzebuje noża. Jeśli stoper zamówienia ucieka daleko do przodu, kucharze
głównie czekają przy piekarniku: zysk jest w robieniu czegoś innego, gdy
piekarnik pracuje. Przy kilku kuchniach ich stopery pracy się sumują, więc
razem mogą wyprzedzić zegar zamówienia.

**Po co to.** Wynik wybiera strategię:
- *CPU ≈ wall* w przebiegu jednowątkowym albo CPU ≈ wall × liczba zajętych
  rdzeni, gdy praca jest rozłożona (liczymy; ćwiczenie 10) → dla kodu w
  czystym Pythonie wątki nie pomogą (GIL); mogą pomóc procesy (wolne rdzenie,
  zadania dość duże wobec przesyłu), lepszy algorytm albo kod natywny (Pillow
  zamiast pętli, ćwiczenie 5).
- *wall ≫ CPU* (czekamy; `sleep`: `real` ≫ `user + sys`) → pomagają wątki i
  `asyncio`, bo czekanie można nakładać; zysku szukaj w ponownym użyciu
  połączeń i w równoległości (ćwiczenia 12–13), nie w szybszym kodzie.
- *ten sam proces serwera, CPU na żądanie niskie, a latencja wysoka* → ktoś
  czeka (na I/O, blokadę albo wolny wątek w puli) albo coś blokuje pętlę:
  profil w trybie wall, hak `trace` httpx, `/health` jako czujnik pętli
  (ćwiczenie 11).

**Częsta pomyłka.** „Profil CPU jest (prawie) pusty, więc nie ma czego
optymalizować." Profil CPU z małą liczbą próbek to *częsty objaw czekania*
(albo pracy natywnej, której preset `gil_only` nie liczy), a nie dowód braku
problemu — a profil wall bywa równie mylący, jeśli czekanie odbywa się na
zawieszonej korutynie (`await`), której profiler nie widzi, bo nie ma ona
stosu. Tę lukę wypełnia pomiar czasu (latencja, `curl -w`, hak `trace`).

---

## Jak to się łączy (mapa)

```
GIL (zwykły build): jeden wątek na raz wykonuje bytecode Pythona
        │
        ├─ threading + CPU-bound w czystym Pythonie ── GIL rywalizacja,
        │       BEZ przyspieszenia (W5, ćw. 10) ── naprawa: ProcessPoolExecutor
        │                        (osobne procesy = osobne GIL,
        │                         koszt: pickle + IPC + brak dzielonej pamięci)
        │
        ├─ threading + kod natywny zwalniający GIL ── może przyspieszyć
        │
        └─ threading + I/O-bound ── GIL zwalniany na czas oczekiwania,
                                     realne przyspieszenie throughput

asyncio: JEDEN wątek, event loop, coroutine oddaje kontrolę
         na await, który się zawiesza
        │
        └─ blokujące wywołanie w async def (W6, ćw. 11)
                │
                └─ event loop STOI → WSZYSTKIE requesty czekają,
                   nie tylko bieżący (globalny skok latencji, np. /health;
                   w profilu: sleep tylko w trybie wall, pętla CPU też w cpu)

Przed wyborem narzędzia: liczymy czy czekamy?
(real vs user + sys, ćw. 10)
```

Teraz przejdź do `10.md` (ćwiczenie: GIL i `ProcessPoolExecutor`).

---
