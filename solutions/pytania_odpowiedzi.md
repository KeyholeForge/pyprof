# solutions/pytania_odpowiedzi.md — klucz odpowiedzi do pytań kontrolnych

Zajrzyj tutaj PO własnej próbie odpowiedzi na pytania kontrolne z każdego
ćwiczenia (`exercises/01.md` … `16.md`).

## Ćwiczenie 1 — Setup i pierwszy flamegraf

1. Szerokość ramki = udział próbek (z wybranego okna czasu), w których dana
   funkcja występuje w tym miejscu stosu, wraz z jej wywołaniami potomnymi —
   nie czas trwania i nie liczba wywołań. Funkcja wywołana raz i trwająca
   długo może mieć węższą ramkę niż funkcja wywołana tysiące razy krótko,
   jeśli ta druga sumarycznie zjada więcej próbek. W trybie CPU kursu
   (`gil_only=True`) próbkowane są tylko wątki trzymające GIL, więc to udział
   w tych próbkach, a nie w całym czasie CPU procesu.
2. Bo `pyroscope.configure()` uruchamia klienta SDK (m.in. wątek zbierający
   próbki i wysyłający je do serwera) — próbki sprzed konfiguracji po prostu
   nie zostaną zebrane; nie ma "dogrywania" profilu wstecz. Wywołanie przy
   starcie sprawia, że profil obejmuje ruch od pierwszego requestu. Z tego
   samego powodu tryb profilera (cpu/wall) wybierasz przy starcie: ponowne
   `configure()`, gdy agent już działa, jest odrzucane (w `pyroscope-io` 1.4.0
   zwraca `False`, a tryb i tagi zostają bez zmian).
3. Profil będzie bardzo "ziarnisty" — przy 1 Hz profiler celuje średnio
   w jedną okazję do próbkowania na sekundę, więc krótkie requesty (5ms) łatwo
   zostają pominięte; przy małym ruchu udziały są zaszumione, a krótkie
   ścieżki kodu mogą w ogóle nie wystąpić. Więcej obserwacji przy
   porównywalnym obciążeniu może zmniejszyć szum losowy — potrzeba ich tylko
   znacznie więcej.

## Ćwiczenie 2 — py-spy

1. `top` to widok NA ŻYWO, odświeżany cyklicznie, agregujący próbki w
   czasie (jak `top` systemowy); `dump` to JEDNORAZOWY snapshot stosu
   wszystkich wątków Pythona w danej dokładnej chwili.
2. `tracemalloc` działa WEWNĄTRZ własnego procesu (Python instrumentuje sam
   siebie) — nie potrzebuje dostępu do pamięci INNEGO procesu. `py-spy`
   czyta pamięć CUDZEGO procesu z zewnątrz, a macOS pozwala na to tylko
   rootowi (lub podpisanemu debuggerowi) — stąd `sudo`. SIP to osobna,
   dodatkowa blokada: nawet root nie odczyta chronionych binarek
   systemowych, np. `/usr/bin/python3`. Na Linuksie podłączenie po PID zwykle
   też wymaga roota, chyba że pozwalają na to polityka ptrace systemu i Twoje
   uprawnienia (np. `CAP_SYS_PTRACE` albo `kernel.yama.ptrace_scope`
   ustawione na 0). W kontenerze Linux uruchomionym z
   `--cap-add SYS_PTRACE` py-spy działa bez `sudo` na procesach tego samego
   kontenera.
3. W fazie filtrowania loadgen losuje dla każdego żądania `grayscale`, `blur`
   i `sepia` z równym prawdopodobieństwem, więc tylko ok. 1/3 losowań to
   sepia (wcześniejsze wgrywanie obrazów to nie filtry). W tej migawce 3 z 5
   zajętych wątków roboczych miały ramkę `_sepia_naive`. To zgodne z
   hipotezą, że żądanie sepii dłużej zajmuje wątek roboczy niż pozostałe
   filtry, ale tego nie dowodzi: jedna migawka to jedna próbka. Zrób kilka
   kolejnych zrzutów w trakcie ruchu, żeby sprawdzić, czy wzorzec się
   powtarza; `py-spy top`, który domyślnie pomija wątki bezczynne, odpowiada
   na inne pytanie (gdzie padają próbki działającego kodu), a nie ile wątków
   jest zajętych. Migawka nie mówi też, ile CPU zużywa sepia — w CPythonie z
   GIL tylko jeden z tych wątków naraz może wykonywać kod Pythona (wątek ze
   statusem `idle` może np. czekać na GIL), więc wykonują się na zmianę, a nie
   równolegle — i nie podaje czasów żądań ani czasu zajęcia wątków; te zmierz
   osobno.

## Ćwiczenie 3 — cProfile + snakeviz

1. cProfile rejestruje obsługiwane zdarzenia wywołań — wywołania i powroty
   funkcji Pythona oraz niektórych funkcji wbudowanych, np. `min`
   (instrumentacja) — a to księgowanie kosztuje
   czas przy każdym zarejestrowanym wywołaniu — im więcej drobnych wywołań
   (jak 9 mln wywołań `min` w pętli pikseli), tym większy narzut. Nie rozkłada
   się on równo na wszystkie funkcje, więc zniekształcone mogą być nawet
   proporcje.
   Profiler próbkujący tylko co jakiś czas zagląda na stos, więc jego narzut
   jest zwykle dużo mniejszy. Narzut ma znaczenie zawsze, gdy odczytujesz
   czasy, a nie liczby wywołań, oraz przy profilowaniu kodu na produkcji pod
   realnym obciążeniem — tam używa się raczej profilera próbkującego
   (py-spy/Pyroscope), a czas pojedynczej funkcji mierzy się offline
   `timeit`. Liczby z mojego przebiegu:
   ten sam obraz trwał ok. 0,7 s na wywołanie w poleceniu `timeit`
   z ćwiczenia 6 i ok. 1,5 s pod cProfile — zgrubne porównanie, nie
   kontrolowany pomiar narzutu.
2. `tottime(A)` to ok. 10% czasu `A` (tylko ciało `A`, bez `B`); `cumtime(A)`
   to 100% czasu `A` (własny czas `A` plus czas w `B`). Względem całego
   profilu obie liczby zależą też od tego, co jeszcze działa poza `A`.
3. Bo skrypt włącza profiler tylko wokół wywołania `_sepia_naive`: otwarcie
   i dekodowanie JPEG oraz konwersja do RGB odbywają się przed `enable()`,
   a warstwy FastAPI/Starlette/HTTP (parsowanie requestu, middleware),
   kodowania odpowiedzi do JPEG ani zapisu w ogóle tu nie ma. W ćw. 1
   Pyroscope próbkuje stosy w działającej usłudze (tryb CPU, wątki z GIL),
   a nie tylko tę funkcję, więc ramki z tej ścieżki (obsługa requestu,
   kodowanie wyniku, middleware) mogą pojawić się na jego flamegrafie, gdy
   trafią w nie próbki — jako udział w próbkach, nie jako rozliczenie czasu
   pojedynczego requestu.

## Ćwiczenie 4 — Tagowanie i czytanie flamegrafów

1. Różne klucze się sumują (próbka ma oba tagi). Ten sam klucz z inną
   wartością: w moim pierwszym przebiegu (pyroscope-io 1.4.0; 3 × 4 s pracy
   CPU, zewnętrzny `k=outer`, wewnętrzny `k=inner`) całe ≈12,5 s CPU trafiło
   do `k=outer`, a `k=inner` dostał 0. Powtórzone przebiegi nie dały stałego
   zwycięzcy: przy tym samym zagnieżdżeniu ≈12 s trafiło do `k=inner`, a 0 do
   `k=outer` (dwukrotnie); w wariancie z dodatkową pracą poza blokiem
   wewnętrznym próbki trafiły w całości do `k=outer` (raz) albo rozdzieliły
   się między obie wartości (dwa razy). Pod którą wartością wyląduje próbka,
   nie jest określone.
   Mechanizm w SDK: pyroscope-io 1.4.0 nie trzyma stosu wartości. Wejście do
   bloku dodaje tag (wątek, klucz, wartość), a wyjście usuwa ten sam tag, więc
   wewnątrz bloku wewnętrznego wątek ma naraz `k=outer` i `k=inner`; nic nie
   przesłania wartości zewnętrznej. Którą z nich pokaże zapisany profil, tego
   powyższe przebiegi nie rozstrzygnęły.
   Wniosek: nie zagnieżdżaj tego samego klucza; do rozróżnienia warstw użyj
   różnych kluczy.
2. Dla jednej ramki odczytaj tooltip: **self** to waga próbek kończących się
   na tej ramce (funkcja wykonywała własny kod), a **total** to waga próbek
   przechodzących przez nią, wraz z jej wywołaniami podrzędnymi. Na
   flamegrafie self to ta część szerokości ramki, której nie przykrywają jej
   dzieci (ramki bezpośrednio pod nią w Pyroscope). Duży self oznacza, że duży
   udział próbkowanego CPU w tym widoku przypadł bezpośrednio na własny kod
   funkcji (jedno długie albo wiele krótkich wywołań — profil tego nie
   rozróżnia), a nie że każde wywołanie jest wolne; duży total przy małym self
   oznacza, że dzieci przykrywają prawie całą jej szerokość, więc koszt leży
   niżej. Tabela grupuje wyniki według funkcji, więc dla funkcji występującej
   w kilku miejscach stosu jej wiersz może się różnić od pojedynczej ramki.
   Wysokość ramki to tylko poziom stosu, nie miara kosztu.
3. Bo jeden proces obsługujący wiele różnych tras miesza w jednym profilu
   koszty zupełnie różnych operacji — bez tagowania nie da się odróżnić
   "ten endpoint zajmuje większość CPU" od "inny endpoint dominuje w profilu i
   przesłania pierwszy" na wspólnym, niepodzielonym flamegrafie. Tagi dzielą
   profil według tras; pokazują rozkład próbkowanego CPU, a nie latencję
   każdego żądania. Zastrzeżenie: tag jest ustawiany na
   wątek, więc dla endpointów `async def` (wspólny wątek pętli) tagi
   współbieżnych żądań się mieszają — dla `def` (synchroniczny handler działa
   na wątku roboczym z puli przez całe swoje wykonanie) są wiarygodne
   (ćwiczenie 11).

**Mini-incydent (krok 6) — czego się spodziewać.** Przeczytaj to dopiero po
zapisaniu hipotezy. U mnie profil CPU pod `endpoint=upload` pokazał
`save_bytes` z ok. 11 % próbek własnych, a obok szerszy parser multipart
(ok. 20 %). To obserwacje z mojego środowiska, nie liczby do odtworzenia, i
nie są bezpośrednio porównywalne: pierwsza to udział self jednej funkcji,
druga — szerokość ramki obejmującej wywołania podrzędne, a udział parsera pod
tagiem jest tylko przybliżony (krok 6). Aby ocenić udział ścieżki zapisu w
próbkowanym CPU, sprawdź jej Total, wraz z wywołaniami podrzędnymi, w
nieprzefiltrowanym profilu `pixelforge` z okna ruchu tylko upload. Jeśli ten
Total jest mały, profil CPU pozwala powiedzieć, że koszt CPU ścieżki uploadu
nie leży głównie w kodzie zapisu pliku. Czego nie widać: `save_bytes` woła
`os.fsync` po każdym kawałku, a gdy dysk kończy zapis, wątek czeka poza CPU —
profiler w trybie CPU (`oncpu=True`, `gil_only=True`) nie zbiera próbek tego
czekania. Próbkowanie CPU nie mówi, jak długo wątek był zablokowany na
`fsync` ani czy to oczekiwanie spowodowało zgłoszoną powolność; do tego
potrzebny jest inny pomiar — tryb wall-clock w ćwiczeniu 11 (u mnie ten sam
`save_bytes` miał tam 59 %, czyli udział próbek wall-clock, którego nie da się
porównać 1:1 z udziałami z trybu CPU) i ćwiczenie 14 o dysku.

## Ćwiczenie 5 — Naprawa naiwnej sepii

1. Operacja macierzowa Pillow wykonuje pętlę po pikselach w kodzie natywnym
   (C), bez narzutu interpretera Pythona na każdy piksel (bajtkod,
   indeksowanie przez obiekt dostępu do pikseli, tworzenie krotek i liczb,
   sprawdzanie typów) — te same współczynniki, dużo mniej „opakowania"
   wokół nich. Obie wersje nadal są O(piksele). Wyniki nie są identyczne bit
   w bit: Pillow zaokrągla każdy kanał do najbliższej liczby całkowitej i
   przycina do 0–255 w tej samej operacji, a pętla obcina przez `int`
   i ogranicza przez `min(255, …)`, więc wartość kanału może różnić się
   o 1 poziom.
2. To zmniejszyłoby OBJAW (mniej pikseli = mniej iteracji = szybciej), ale
   NIE naprawiłoby PRZYCZYNY (algorytm nadal byłby O(piksele) w czystym
   Pythonie) — dla oryginalnego rozmiaru obrazu problem by wrócił. Zmieniłoby
   też wynik (mniejszy obraz), więc w ogóle nie jest naprawą.
3. Gdyby otagowane żądania grayscale zużywały więcej próbkowanego CPU
   (z GIL), `filter=grayscale` mógłby mieć największy Total korzenia
   w widoku `endpoint=filter`. Posortuj tabelę po Self w widoku
   `filter=grayscale`, żeby zobaczyć, gdzie trafia ta waga — np. własna pętla
   w Pythonie albo nieoptymalna konwersja kolorów wywoływana z gałęzi
   `grayscale` w `apply_filter`; funkcja o największym Self całego endpointu
   nie musi pochodzić z tego filtra. Samo wolne żądanie nie przesądza żadnego
   z tych rankingów i nie zakładaj z góry, że wszystkie filtry mają tę samą
   klasę wady. Gdyby wolna część była kodem natywnym zwalniającym GIL, ten
   profil CPU (`gil_only=True`) mógłby jej prawie nie pokazać — zmierz czasy
   żądań (krok 3) i użyj profilu wall-clock (ćwiczenie 11).

## Ćwiczenie 6 — Mikrobenchmarki

1. Przy włączonym automatycznym cyklicznym GC zbieranie może ruszyć w trakcie
   mierzonej pętli i wtedy jego praca wlicza się do czasu; wyłączenie GC
   sprawia, że przebiegi łatwiej porównać. Ale zbieranie uruchamia nadwyżka
   alokacji obiektów-kontenerów — często alokacji samego mierzonego kodu — więc
   jego praca może być częścią rzeczywistego kosztu (`04a-cpu-od-srodka.md`,
   „Pułapki mikrobenchmarków”). Przy wyłączonym GC kod tworzący wiele
   kontenerów, które zostają przy życiu albo tworzą cykle referencji, może
   wyglądać na szybszy, niż będzie w aplikacji. Zliczanie referencji działa
   dalej: krótko żyjące obiekty bez cykli i tak są zwalniane od razu. Jeśli
   ten koszt należy do tego, co mierzysz, włącz GC w setupie
   (`-s "import gc; gc.enable()"` razem z resztą setupu) i zanotuj ten wybór.
2. Mikrobenchmark mierzy TYLKO wywołanie jednej funkcji na już zdekodowanym
   obrazie. Czas żądania z ćwiczenia 5 (krok 3) obejmuje też odnalezienie
   uploadu, dekodowanie JPEG, konwersję do RGB, kodowanie JPEG, zapis pliku
   wyniku (z `fsync` po każdym fragmencie, W4), HTTP, a pod obciążeniem także
   kolejkowanie i rywalizację o GIL, połączenia i dysk. Profil CPU
   w Pyroscope nie mierzy czasu żądania: przy `oncpu=True, gil_only=True`
   szacuje podział czasu CPU z próbek wątków trzymających GIL. Nie mierzy
   czasu czekania i pomija pracę natywną, którą Pillow wykonuje po zwolnieniu
   GIL. Trzy różne widoki, trzy różne liczby; żaden nie zastępuje
   pozostałych.
3. Nie. W Twoim mikrobenchmarku akumulator jest zmienną lokalną funkcji, którą
   buduje `timeit`, więc CPython często może powiększyć napis w miejscu, bez
   kopiowania dotychczasowego tekstu (optymalizacja, nie gwarancja języka —
   `04a-cpu-od-srodka.md`). Nie gwarantuje to kosztu jednej linii
   niezależnego od długości wyniku: dopisanie może nadal skopiować cały
   dotychczasowy tekst, np. gdy trzeba przenieść bufor albo dopisywana linia wymaga
   szerszej reprezentacji Unicode. Jeśli każde dopisanie kopiuje narastający
   tekst — np. gdy do budowanego napisu istnieje druga referencja (ćwiczenie
   9, ★ Bonus B, `concat_keep`), gdy akumulator jest zmienną globalną albo
   atrybutem, albo gdy sklejasz `bytes` — to przy liniach podobnej długości
   łączny koszt kopiowania jest kwadratowy względem liczby linii. Iloraz
   obu wersji nie musi rosnąć między 500 a 100 000 linii; porównaj te dwa
   przypadki na podstawie swoich pomiarów. O tym, czy
   różnica ma znaczenie, decyduje jej wartość bezwzględna na tle reszty pracy
   w żądaniu (w ćwiczeniu 9 każdy wiersz raportu otwiera też plik obrazu),
   a nie iloraz: spójrz na zanotowaną różnicę bezwzględną dla 500 linii (µs)
   i dla 100 000 linii (ms).

## Ćwiczenie 7 — tracemalloc

1. `tracemalloc` zapisuje TYLKO bloki przydzielone (albo zmienione
   w rozmiarze) PO wywołaniu `start()`. Włączenie śledzenia nie dopisuje
   wstecz bloków, które już istnieją (np. z zaimportowanych modułów): nie
   mają zapisanego miejsca powstania, więc `take_snapshot()` ich nie
   obejmuje — chyba że taki blok po `start()` zmieni rozmiar przez śledzony
   alokator; wtedy może się pojawić w linii zmiany rozmiaru.
2. Pierwsze wywołanie na świeżym procesie nie pokaże nic (`top_allocations: []`
   i `note`): samo włącza śledzenie, a przed nim nic nie zapisywano (samo
   `take_snapshot()` przy wyłączonym śledzeniu zgłosiłoby błąd; pustą listę
   zwraca Twoja implementacja, a endpoint umieszcza ją w `top_allocations`
   i dodaje `note`). Jeśli `PIXELFORGE_TRACEMALLOC=1` włączyło śledzenie
   w `lifespan` (po zaimportowaniu modułów aplikacji), pierwsza migawka może
   już pokazać żywe śledzone bloki przydzielone później, w tym alokacje
   wykonane podczas późniejszych importów. Włączenie śledzenia nie dopisuje
   wstecz wcześniejszych alokacji (poza blokiem później zmienionym
   w rozmiarze, zob. odpowiedź 1). Aby śledzić importy sprzed `lifespan`,
   włącz śledzenie przy starcie interpretera (`PYTHONTRACEMALLOC=1` albo
   `python -X tracemalloc`).
3. Pokazałoby ZMIANĘ netto w każdej linii między dwoma momentami
   (`size_diff`, `count_diff`, dodatnie albo ujemne) zamiast wszystkiego, co
   nadal żyje. Łatwiej wtedy zauważyć coś, co stale rośnie, bo linie stałe
   (start, jednorazowe alokacje) mają różnicę bliską zera. Różnica zero nie
   znaczy, że w międzyczasie nic nie przydzielono ani nie zwolniono — tylko
   że zmiana netto jest zerowa.
4. Z pojedynczego wyniku nie wiesz. Migawka pokazuje śledzone bloki żywe
   w tej chwili, pogrupowane według linii alokacji; jeden odczyt nie odróżnia
   bufora żądania, które jeszcze trwa, od bloku trzymanego na stałe. Jeśli dwa
   odczyty zrobione po zakończeniu ruchu pokazują, że `size_kb` i `count` tej
   linii rosną, bloki z tej linii przeżywają żądania, które je przydzieliły,
   więc coś trzyma do nich referencje. Kto je trzyma, odczytujesz z kodu:
   `THUMBNAIL_CACHE[cache_key] = data` w `get_thumbnail` zachowuje każdą
   wygenerowaną miniaturę, a cache nie ma limitu (wada W1, ćwiczenie 8).
   `count` to liczba śledzonych bloków z tej linii, nie liczba wpisów cache
   (`len(THUMBNAIL_CACHE)`).

## Ćwiczenie 8 — memray i cache bez limitu

1. Bez tej flagi flamegraf memray pokazuje śledzone alokacje żywe w chwili
   szczytu śledzonej pamięci w czasie nagrania (high-water mark memray);
   alokacji zwolnionych przed tą chwilą w nim nie ma. `--leaks` pokazuje
   śledzone alokacje wykonane w czasie nagrania i nadal niezwolnione, gdy
   się skończyło. Żaden z nich nie pokazuje trendu: w raporcie wycieków cache,
   prawdziwy wyciek, importowane moduły i pamięć, którą alokator trzyma do
   ponownego użycia, wyglądają tak samo — rozróżniasz je po tym, czym jest
   ramka, czytając kod i mierząc ponownie przy kontrolowanym ruchu.
2. FIFO usuwa według KOLEJNOŚCI DODANIA, niezależnie od tego, czy wpis jest
   często używany; LRU usuwa według OSTATNIEGO UŻYCIA. Różnica ma znaczenie,
   gdy pewne miniatury są odpytywane dużo częściej niż inne (np. popularny
   obraz w rozmiarze 128px) — LRU zatrzyma "gorące" wpisy, FIFO mogłoby je
   wyrzucić mimo częstego użycia. loadgen losuje jednostajnie, więc żaden
   klucz nie ma większego prawdopodobieństwa żądania w obrębie serii — nie ma
   gorących miniatur; w tym ćwiczeniu nie porównujemy współczynników trafień
   LRU i FIFO. Limit 200 jest po to, żeby ograniczyć liczbę wpisów, a nie
   żeby cache był skuteczny.
3. Zyskujesz bezpieczne wątkowo LRU w jednej linii, ze statystyką trafień
   i chybień (`get_thumbnail.cache_info()`); `get_thumbnail(image_id: str,
   size: int)` ma hashowalne argumenty, więc klucz `(image_id, size)`
   działa. Tracisz bezpośredni dostęp: nie ma `THUMBNAIL_CACHE` do
   podejrzenia (nie ma `len(THUMBNAIL_CACHE)` do Bonusu) ani sposobu na
   usunięcie jednego wpisu — jest tylko `cache_clear()` dla wszystkich.
   Kluczem są dokładnie argumenty wywołania, więc gdyby funkcja dostała
   kiedyś argument niehashowalny albo argumenty oznaczające tę samą
   miniaturę, ale porównujące się jako różne, dekorator przestałby pasować.
   Jednoczesne chybienia dla tego samego klucza mogą policzyć miniaturę
   dwa razy, tak samo jak w wersji ręcznej (jej blokada chroni tylko
   operacje na cache). Oba sposoby ograniczają liczbę wpisów, nie ich bajty.
   Dekorator zastępuje `THUMBNAIL_CACHE`: usuń słownik z ciała funkcji,
   inaczej dalej rośnie pod spodem. Do Bonusu odczytaj wtedy
   `get_thumbnail.cache_info().currsize`.
4. Niekoniecznie. RSS mierzy pamięć rezydentną całego procesu. Po naprawie
   proces nadal może trzymać wpisy do limitu, resztę swojej pamięci (importy,
   bufory używane przy dekodowaniu obrazów) i pamięć, którą alokatory
   zachowują do ponownego użycia, zamiast oddać ją systemowi, więc po
   poprawnej naprawie RSS może zostać powyżej wartości startowej. Rozstrzygasz
   osobnymi kontrolami. Liczba wpisów mieści się w limicie
   (`python check.py ex08` albo pole z Bonusu w działającej aplikacji) — to
   jest sprawdzenie samej naprawy. Przy tych samych ustawieniach generatora
   zapisz, czy RSS się wypłaszcza i czy widoczne `size_kb` i `count` linii
   alokacji nadal zmieniają się między odczytami, a brak wiersza zaznacz
   osobno; żaden z tych odczytów nie dowodzi limitu wpisów.
5. Oba mogą wyglądać jak rosnący RSS, ale cache rośnie od *nowych kluczy* (liczba
   wpisów idzie za różnymi kluczami), a prawdziwy wyciek od *ilości pracy*,
   także identycznych żądań. Eksperyment: w zakończonych porcjach powtarzaj
   wiele razy jedno istniejące żądanie (jedno ID obrazu w jednym rozmiarze),
   a osobno wysyłaj żądania z nowymi kluczami; po każdej porcji odczytaj
   liczbę wpisów (pole z Bonusu) i żywe obiekty, śledzone bloki albo
   niezwolnione alokacje natywne.
   W tym cache powtórzenia nie dokładają wpisów, a nowe klucze dokładają
   (przed naprawą). Jeśli liczba żywych obiektów rośnie po każdej
   zakończonej porcji identycznej pracy, gdy nic nie czeka w kolejce, zbadaj
   wyciek. To wskazówka, a nie sam werdykt (`06a-pamiec-cpythona.md`):
   identyczne żądania mogą też zasilać zaległą pracę (patrz na długość
   kolejki podczas ruchu i po nim), a wyciek może siedzieć
   na ścieżce, której twoje żądania nie dotykają. Nasze W1 to cache bez
   limitu; prawdziwy wyciek (W1b) jest w ćwiczeniu 9.

## Ćwiczenie 9 — Prawdziwy wyciek pamięci (W1b)

1. Powtórz **to samo** żądanie wiele razy, porcja za porcją, i patrz na RSS
   oraz liczbę żywych obiektów. Dla cache powtórzone klucze po pierwszym
   trafieniu nic nie dokładają (miniatura: jeden klucz, jeden wpis); dla
   wycieku liczba żywych obiektów rośnie z liczbą żądań (potok:
   `live_pipelines` większe o 2000 po każdej serii 2000 żądań). Co to
   pokazuje: liczba instancji jest większa po każdej zakończonej serii
   identycznych żądań, gdy nic nie czeka w kolejce (dla cache powtórzone
   klucze nic nie dokładają); płaski vs liniowy RSS jest z tym zgodny, ale sam
   RSS nie odróżnia cache, wycieku i zaległej pracy.
2. Oba mówią, **kto zaalokował**. Widok „top" w tracemalloc grupuje po
   najgłębszej ramce (tu linia w `PIL/Image.py`, w `tobytes`; linia 895
   w Pillow 13.0.0); memray zachowuje cały stos, więc nad tym samym liściem
   pokazuje `apply_pipeline` → `FilterPipeline.run` → `node.last_output =
   img.tobytes()`. Bajty zaalokowała Pillow, ale na polecenie naszej linii.
   Żaden nie mówi, **kto trzyma** — to `gc.get_referrers`.
3. `FilterPipeline` ← metoda związana `on_progress` ← lista nasłuchujących ←
   `EventBus` (`EVENTS`) ← słownik modułu `app.pipeline`. Naprawa A usuwa ogniwo
   „nowy graf przy każdym żądaniu, rejestrujący się w szynie" (graf jest jeden, a
   lista nie rośnie). Naprawa B zrywa ogniwo „lista trzyma metodę"
   (`EVENTS.unsubscribe` w `finally`); graf wciąż powstaje przy każdym żądaniu.
4. Bo `EVENTS.publish` woła każdego nasłuchującego, a wyciek zostawia ich coraz
   więcej: każdy żywy graf dokłada jedno wywołanie do każdego rozesłania, więc
   koszt jednego rozesłania (`publish_us`) rośnie liniowo z liczbą
   nasłuchujących. Każde żądanie publikuje 3 zdarzenia (po jednym na węzeł),
   więc razem z tym zwalniają żądania — porównaj czasy serii przed naprawą i po.
5. Gdy graf musi być per żądanie (stan żądania w obiekcie) i nie wolno go
   współdzielić. `WeakMethod` nie przedłuża życia `self`: gdy znika ostatnia
   zwykła referencja, wpis usuwa callback szyny (0 żywych grafów po 50
   żądaniach w ★ Bonusie A). Różnica wobec `finally`: `finally` wyrejestrowuje
   jawnie i deterministycznie (też gdy ktoś trzyma graf z innego powodu);
   `WeakMethod` zależy od tego, że nic innego go nie trzyma, działa tylko dla
   metod związanych (subskrypcja lambdy albo zwykłej funkcji rzuca
   `TypeError`; zwykły `weakref.ref` do lambdy umarłby od razu) i ukrywa brak
   wyrejestrowania zamiast go naprawić.

### ★ Bonus B (W7) — co pokazuje pomiar

- Kroki 2 i 4: optymalizacja in-place może zadziałać, gdy budowany string nie
  ma innej referencji (typowo lokalna zmienna w funkcji) — wtedy CPython
  rozszerza bufor zamiast kopiować. Tak jest w `generate_batch_report_broken`,
  więc `+=` jest tam praktycznie liniowe, a różnica `p50`/`p95` mieści się
  w szumie między przebiegami. Przy drugiej referencji (`keep = r`),
  akumulatorze w atrybucie albo zmiennej globalnej albo dla `bytes` kopiowanie
  wraca (`concat_keep` w kroku 4). Nie jest to gwarancja języka, tylko
  szczegół implementacji (`04a-cpu-od-srodka.md`).
- Krok 3: czołówka profilu to operacje na plikach (`_io.open`,
  `JpegImagePlugin._open`, odczyt nagłówka), nie sklejanie — sklejanie to
  znikomy udział czasu, więc jego przyspieszenie daje mniej więcej tyle, ile
  wynosi ten udział (Amdahl).
- Po co pomiar „przed": bez niego nie wiesz, czy zmiana cokolwiek dała — a jak
  tu, czy w ogóle była potrzebna. O tym, czy różnica jest szumem, możesz
  powiedzieć dopiero wtedy, gdy znasz skalę wahań z powtórzeń.

## Ćwiczenie 10 — GIL

1. `ProcessPoolExecutor` wysyła funkcję i jej argumenty do procesu roboczego
   przez kolejkę, więc musi je ZPICKLOWAĆ — przy każdej metodzie startu (na
   macOS domyślnie `spawn`). Pickle zapisuje funkcję przez jej importowalną
   nazwę na poziomie modułu; lambda ani funkcja zagnieżdżona takiej nazwy nie
   mają (brak stabilnej ścieżki importu), więc picklowanie się nie udaje i
   trzeba użyć funkcji zdefiniowanej na poziomie modułu.
2. Tak, przyspieszyłaby — `time.sleep()` (i każde blokujące I/O) ZWALNIA GIL
   na czas oczekiwania, więc inne wątki mogą wtedy działać. To dokładnie
   przypadek I/O-bound, gdzie wątki w Pythonie SĄ użyteczne.
3. Większe zużycie pamięci (osobna kopia interpretera per proces), koszt
   uruchomienia procesu (wolniejszy niż wątku) i koszt serializacji danych
   przekazywanych między procesami (nie dzielą pamięci jak wątki).
4. Zadanie jest CPU-bound (liczymy), a procesy rozłożyły pracę na kilka
   rdzeni: czas CPU (`user + sys`, 9,5 s) to ok. 3,8 raza czas zegarowy
   (9,5 / 2,5 = 3,8), więc średnio prawie 4 rdzenie były zajęte. Porównaj
   `user + sys` z twoim przebiegiem sekwencyjnym: jeśli jest podobne, procesy
   wykonały tę samą pracę, tylko rozłożoną. Jeśli `real` ≈ `user + sys` przy
   `sequential` i `threads` — wątki nic nie dają (GIL); jeśli
   `real` ≫ `user + sys` — zadanie czeka, i wtedy wątki lub `asyncio` pomagają.

## Ćwiczenie 11 — Sync-w-async

1. `asyncio.sleep()` jest korutyną — w punkcie `await` ODDAJE sterowanie
   event loopowi, który w tym czasie może obsłużyć inne zadania.
   `time.sleep()` to zwykła funkcja blokująca WĄTEK, w którym działa event
   loop — nic innego nie może się wykonać, dopóki nie wróci.
2. Nie zamroziłoby event loopa — FastAPI uruchamia endpointy `def` (nie
   `async def`) w osobnym wątku puli (threadpool), więc blokujące
   wywołanie w nich blokuje TYLKO ten jeden wątek workera, nie główny event
   loop obsługujący pozostałe `async def`.
3. Profil cpu nie pokazał próbek własnych `fetch_image`, bo wątek *spał*: tryb cpu liczy tylko czas, gdy
   wątek trzyma GIL i wykonuje kod, a `time.sleep()` GIL zwalnia. „Pusty profil
   cpu" nie dowodzi braku problemu — znaczy tylko, że w tym oknie profiler nie
   znalazł tam kodu Pythona wykonywanego z GIL: wątek może czekać (I/O, `sleep`),
   wykonywać kod natywny, który zwalnia GIL, albo filtr lub okno czasu są złe (albo
   dane jeszcze nie dotarły — stąd sprawdzenie bez `endpoint` w kroku 7).
   Pierwszy ruch w takiej sytuacji to „liczymy czy czekamy?" (czas zegarowy kontra
   CPU), potem profil wall albo pomiar opóźnienia `/health`.
4. Tryb wall próbkuje wszystkie wątki, także te, które w danej chwili nie trzymają
   GIL (śpiące w `sleep`, czekające na gnieździe, stojące w `fsync`). Przy
   `gil_only=True` profiler pytałby tylko wątki z GIL i właśnie te wątki byłyby
   wycięte z profilu — więc wątki śpiące, czekające na gnieździe i stojące w `fsync`
   zniknęłyby tak samo jak w trybie cpu.
5. W kroku 8 `time.sleep` blokuje wątek pętli i ten wątek stoi w `fetch_image` —
   stos istnieje, więc profil go widzi. W kroku 9 `await asyncio.sleep(2)` zawiesza
   *korutynę*: nie ma jej na żadnym wątku (wątek pętli wraca do `select()` i obsługuje
   inne zadania), więc nie ma stosu do zapróbkowania — profil wall pokazuje pętlę
   czekającą na zdarzenia (`KqueueSelector.select` na macOS, `EpollSelector.select`
   na Linuksie), a nie `fetch_image`. Czekanie na `await`
   mierzysz czasem: latencją żądania (loadgen), `curl -w '%{time_total}'` albo
   hakiem `trace` w `httpx` (ćwiczenie 13).
6. Blokada przez `fsync` (wada W4): `upload_image` jest `async def`, a na jego
   ścieżce `save_bytes` zapisuje plik synchronicznie i po każdym kawałku woła
   `fsync` — na wątku pętli. `fsync` zwalnia GIL, więc profil cpu widzi tylko
   pythonową część zapisu, a wall także czas, w którym wątek stoi w `fsync`. Naprawa
   w ćwiczeniu 14.

## Ćwiczenie 12 — TCP, współdzielony klient

1. Handshake TCP to operacja na poziomie SYSTEMU/sieci — nawet gdybyś miał
   milion obiektów Pythona wskazujących na to samo połączenie, to liczy się
   fizyczne połączenie sieciowe; reużycie klienta pozwala bibliotece
   REUŻYĆ realny socket zamiast otwierać nowy.
2. Bez `aclose()` zamknięcie aplikacji nie zamyka jawnie puli. Dopóki proces
   działa, jej połączenia i inne zasoby mogą zostać, np. w testach, które
   wiele razy uruchamiają i zatrzymują aplikację w jednym procesie; serwer
   może sam zamknąć swoją stronę (tu nginx po 65 s bezczynności). Po
   zakończeniu procesu system i tak zwalnia jego deskryptory, więc szkodą jest
   wyciek zasobów w długo żyjących procesach, a nie zepsute zamknięcie.
   `aclose()` wiąże zamknięcie puli z cyklem życia aplikacji.
3. Widać pracę CPU wykonaną z GIL: budowę klienta i nawiązywanie połączenia
   (`_connect` razem z funkcjami, które wywołuje; ta ramka może być szersza z tych dwóch).
   Nie widać czekania na sieć (`await`: zawieszonej korutyny nie ma na stosie wątku) ani tej
   części budowy klienta, która idzie ze zwolnionym GIL (ładowanie certyfikatów CA w OpenSSL;
   `gil_only=True` ją pomija). W wall szukaj konstruktora, a osobno pętli czekającej w `select`.
   Najpewniej rozstrzyga **liczba połączeń** (`nginx_status`, dla sprawdzonej
   serii 200 pobrań: szacunek wynosi ok. jedno połączenie na
   pobranie przed naprawą i tylko kilka po niej); czas pojedynczego pobrania (w
   moim wcześniejszym przebiegu ok. 70 → 31 ms) i CPU na pobranie pokazują koszt wady, ale same nie
   pokazują, że pochodzi z połączeń.

## Ćwiczenie 13 — Fan-out

1. Bo domyślnie pierwszy wyjątek w którejkolwiek korutynie trafia od razu do
   `await` na `gather` — endpoint kończy się błędem (HTTP 500), a wyniki
   pozostałych pobrań przepadają, także tych, które już się skończyły.
   Pobrania jeszcze w toku **nie są anulowane**: działają dalej (i zapisują
   swoje pliki) już po zwróceniu błędu. `return_exceptions=True` albo łapanie
   błędu w `_one` zamienia błąd w zwykły wynik.
2. Bo sekwencyjność to *kolejność w czasie* kolejnych `await`, a nie praca stojąca na
   wątku. Zawieszonej korutyny nie ma na stosie żadnego wątku, więc profil nie ma
   jej czego zapróbkować — widzisz głównie czekającą pętlę (`KqueueSelector.select`
   na macOS, `EpollSelector.select` na Linuksie), która nie mówi, na które
   żądanie czeka ani że pobrania idą po kolei. Czas żądania i hak `trace`
   pokazują to wprost: w wersji sekwencyjnej każde żądanie wychodzi dopiero po
   odpowiedzi na poprzednie (każdy odstęp to całe jedno pobranie), w `gather`
   wszystkie osiem wychodzi niemal w tej samej chwili. „Stoi na wątku"
   (`time.sleep` w `async def`) różni się od „zawieszona korutyna" tym, że
   w pierwszym przypadku wątek faktycznie jest w funkcji.
3. Bo czekanie na sieć nie jest pracą wątku. Każde pobranie wysyła żądanie i
   w punkcie `await` oddaje sterowanie pętli zdarzeń; pętla czeka jednym
   wywołaniem `select()` na wszystkie gniazda naraz i wznawia tę korutynę, do
   której przyszła odpowiedź. GIL nie tłumaczy tego zysku: ogranicza kilka
   wątków wykonujących bajtkod Pythona, a tu wątek jest jeden. Przyspieszenie
   bierze się z NAKŁADANIA SIĘ oczekiwań na I/O, a nie z równoległego wykonywania
   czegokolwiek.
4. Bez opóźnienia prawie nie ma czego nakładać: z czasu batcha zostaje praca
   lokalna — obsługa żądania i zapis plików (`save_bytes`) — oraz krótka droga
   do `origin` i z powrotem. Pracy lokalnej `gather` nie nakłada, bo działa ona
   na wątku pętli kawałek po kawałku (w moim wcześniejszym przebiegu batch 8 URL-i
   trwał ok. 17–24 ms sekwencyjnie i ok. 17–19 ms z `gather`). Zysk jest
   największy przy dużym RTT (zdalne API, inna strefa), wolnym upstreamie albo
   wielu niezależnych hostach — im dłuższe oczekiwanie względem pracy lokalnej,
   tym więcej do nałożenia.

## Ćwiczenie 14 — Dysk

1. System operacyjny buforuje zapisy WEWNĘTRZNIE niezależnie od tego, jak
   duże kawałki podajesz w `write()` — dzielenie na małe kawałki po stronie
   Pythona nie zmienia tego, co i tak dzieje się w warstwie systemowej;
   jedyne co robi, to mnoży liczbę wywołań systemowych.
2. Tylko wtedy, gdy każdy kawałek sam w sobie jest użytecznym punktem
   odzyskania, który musi przetrwać awarię systemu albo utratę zasilania — np.
   dziennik dopisywany na końcu, w którym każdy wpis potwierdzasz komuś dopiero,
   gdy jest na urządzeniu, a po restarcie wznawiasz od ostatniego pełnego wpisu.
   Sama śmierć procesu nie jest takim przypadkiem: dane przekazane systemowi
   przez `flush()` przeżywają ją z `fsync` i bez niego; z procesem ginie tylko
   to, co jest jeszcze w buforze Pythona. Dla całego obrazu, który przydaje się
   dopiero kompletny, `fsync` po każdym kawałku nie daje użytecznego punktu
   odzyskania: po awarii w połowie plik i tak jest niekompletny. Jeden `fsync`
   na końcu też nie robi z zapisu „wszystko albo nic": awaria wciąż może
   zostawić obcięty plik. Do tego zapisuje się plik tymczasowy, robi na nim
   `fsync` i przenosi go na miejsce przez `os.replace()` (na Linuksie także
   `fsync` katalogu).
3. `os.fsync` zwalnia GIL na czas czekania na urządzenie, a w trybie cpu
   (`oncpu=True, gil_only=True`) profiler próbkuje tylko wątek, który trzyma GIL
   i działa na CPU — wątek stojący w `fsync` jest więc niewidoczny. Tryb wall
   (`oncpu=False, gil_only=False`) próbkuje też wątki czekające bez GIL, a
   czekanie trafia na `save_bytes`, funkcję Pythona, która wywołała `fsync`.
4. Bo to inny rodzaj I/O: raport OTWIERA wiele plików (`Image.open`, `exists` i
   `stat` dla każdego wiersza raportu; w kółko te same 100 plików z puli,
   prawdopodobnie z page cache) i nic nie zapisuje, więc buforowanie ZAPISU i
   `fsync` nie mają z tym nic wspólnego. Koszt bierze się z LICZBY operacji
   otwarcia pliku, więc zmniejszyć go można tylko, nie otwierając plików (np.
   cache metadanych) albo skracając raport.
5. Na Linuksie `fsync` opróżnia też cache zapisu dysku, jeśli dysk go ma, więc na
   takim dysku każde ze 185 wywołań może kosztować realny czas; na macOS
   `os.fsync` przekazuje dane do dysku bez opróżniania jego cache (robi to
   dopiero `F_FULLFSYNC`), więc zwykle jest dużo tańszy, a cała wada kosztuje
   odpowiednio mniej (porównaj swoje wyniki `os.fsync` i `F_FULLFSYNC` z kroku
   5). Realny koszt zależy od dysku: na SSD, który chroni swój cache przed
   zanikiem zasilania, albo w RAM (tmpfs) nawet linuksowy `fsync` jest zwykle
   tani.

## Ćwiczenie 15 — Porównywanie profili

1. Bo tag `version` ustawia się przy starcie procesu (ponowne `configure()` w
   działającym procesie jest odrzucane: zwraca `False`), a masz jedną instancję: w
   jednym procesie nie da się mieć jednocześnie kodu z `_sepia_naive` i bez niego.
   Porównanie wymaga dwóch OSOBNYCH przebiegów (restart między nimi), a nie dwóch
   tagów naraz. Przy dwóch instancjach działających obok siebie, każdej z własnym
   `version` (np. wdrożenie canary), porównanie równoczesne jest możliwe; to nie jest
   ten układ.
2. Np. wstrzykiwać tag `version` automatycznie z hasha commita/numeru
   release'u w pipeline CI/CD (zamiast ręcznie edytować `tags={}` w kodzie),
   żeby KAŻDE wdrożenie samo się otagowało bez ręcznej pracy.
3. Nie wprost — profil CPU pokazuje GDZIE jest spędzany czas, ale nie
   mówi, CZY to dlatego, że kod się zmienił, czy dlatego, że dane
   (rozmiar/liczba obrazów) się zmieniły; trzeba by dodatkowo porównać
   charakterystykę ruchu i danych między okresami (np. liczby żądań per scenariusz
   z loadgenu, rozmiary wgrywanych obrazów). Profil może dać wskazówkę: ramka,
   której wcześniej nie było (tu `_sepia_naive`), wskazuje inną ścieżkę kodu, ale
   ścieżkę kodu mogą wybierać też dane, więc sprawdź także ruch. W tym ćwiczeniu
   przyczynę znasz z własnej zmiany; profil i ruch mają być z nią tylko zgodne.
4. Bo oba przebiegi mogą mieć inną liczbę żądań i inną łączną wagę próbek: sekundy
   zależą od obciążenia, a udział funkcji w próbkach jej wersji pokazuje, na co ta
   wersja wydaje próbkowany czas (w trybie cpu: czas z GIL). Funkcja niewołana w
   jednej wersji (tu `_sepia_naive` w `v2-fixed`) ma tam zero w zwróconym profilu.
   Mniejszy udział innej funkcji może wynikać z większej wagi całego profilu,
   mniejszej wagi Self lub obu zmian, a mniejsza waga Self nie musi oznaczać, że
   funkcja działa szybciej: mogła wykonać się rzadziej (przy stałej współbieżności
   wolniejsza wersja może ukończyć mniej operacji łącznie) albo przetworzyć inne
   dane. Dlatego czytaj udziały obok obu wag i liczb żądań per scenariusz. Przy 4×
   mniejszej liczbie żądań porównanie samych sekund mieszałoby dwie rzeczy:
   funkcja może mieć mniej sekund tylko dlatego, że wykonała się mniej razy.
   Sekundy Self podzielone przez liczbę operacji raportowanych przez loadgen to
   wskaźnik opisowy przebiegu, nie koszt wywołania ani żądania wykonującego tę
   funkcję; profil może obejmować też wgrywanie puli, którego nie ma w
   podsumowaniu generatora.

## Ćwiczenie 16 — Finał

Pytania w tym ćwiczeniu dotyczą Twojego WŁASNEGO procesu diagnozy — nie ma
jednej poprawnej odpowiedzi. Punkty odniesienia:
1. Najtrudniej rozdzielić wady o nakładających się objawach. W tym finale ogon
   `/health` ma co najmniej dwa możliwe źródła: sepię (W2), której wątki puli trzymają
   GIL, i W6, która blokuje pętlę zdarzeń na 0,3 s naraz. W moim teście izolującym ogon
   bez W2 nadal był, a bez W6 był mniej więcej taki jak w finale — więc ogon nie pokazuje,
   że W6 jest obecna. Rozdziela je profil: W2 widać w cpu i wall, W6 tylko
   w wall (`fetch_image`). Druga pułapka: W1 w ogóle nie ma sygnału w fazie A — bez
   osobnej fazy pamięciowej wniosek „pamięć jest w porządku" byłby fałszywy.
2. Żadne jedno narzędzie nie wystarczy. Pyroscope w wall jest najbliżej
   „uniwersalnego" (pokazuje CPU i blokady na wątku), ale nie przypisuje czekania na
   `await` do czekającego żądania (W3: tam rozstrzyga licznik połączeń i czas), nie wskaże wzrostu pamięci
   w czasie (W1: RSS i `tracemalloc`/memray) i nie powie sam, które wady dają objaw
   o więcej niż jednej możliwej przyczynie (potrzebny test izolujący z pomiarem
   `/health`).
3. Bez profilera wykryjesz: W3 (licznik połączeń `accepts` ≈ `requests`, czas
   żądania), W1 (RSS rośnie monotonicznie) i z grubsza to, że coś opóźnia nawet
   trywialne żądania (ogon `/health` przy niskiej medianie — mogą go dać i W2, i W6,
   więc sam ogon nie mówi która). Profilu realnie wymaga wskazanie *miejsca*: W2
   (która funkcja
   zjada procesor — `_sepia_naive`), `fetch_image` jako źródło blokady (W6) i linia
   `images.py:90` (W1, przez tracemalloc/memray); sam stoper nie powie, gdzie szukać.
