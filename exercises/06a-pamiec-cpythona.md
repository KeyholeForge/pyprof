# 06a. Czytanka: pamięć CPythona od środka

Czytanka, nie ćwiczenie — bez zadań i kryteriów „done". Cel: zbudować mapę
pojęć zanim wejdziesz w ćwiczenia 7-9 (blok C: pamięć). Każde pojęcie w
schemacie:

> **Definicja** → **Intuicja/analogia** → **Po co to** → **Częsta pomyłka**

Wracaj tu, gdy coś przestanie się spinać. Krótkie definicje powiązanych pojęć
są w `slownik.md`.
Zakłada znajomość refcountingu, GC generacyjnego i pymalloc z `00-teoria.md` —
tu pogłębiamy te tematy pod kątem konkretnej diagnostyki.

---

## `sys.getsizeof` a rzeczywisty rozmiar obiektu

**Definicja.** `sys.getsizeof(obj)` zwraca *płytki* rozmiar obiektu: liczbę
bajtów zajmowanych przez SAM obiekt — jego nagłówek (m.in. wskaźnik na typ,
licznik referencji `ob_refcnt`) plus jego bezpośrednie dane, plus narzut
odśmiecacza, jeśli obiekt jest typu zarządzanego przez GC (kontenery, np.
listy, słowniki i krotki — nawet gdy GC akurat nie śledzi tego konkretnego
obiektu). NIE przechodzi po referencjach, więc nie liczy obiektów, do których
dany obiekt się odwołuje. Każdy obiekt Pythona ma narzut nagłówka — nawet
pusty `object()` ma niezerowy płytki rozmiar (zależny od buildu), zanim
doliczysz cokolwiek „użytecznego". Dla kontenerów (lista, słownik, krotka)
`getsizeof` liczy SAM kontener (jego własną strukturę z referencjami do
elementów — w słowniku tablicę hashującą), NIE elementy wewnątrz niego.

**Intuicja.** Wyobraź sobie biuro: segregator to obiekt, a karteczka „patrz
segregator B" to referencja. Lista to segregator-spis pełen takich karteczek.
`getsizeof` waży tylko spis — jego okładkę i karteczki — a nie segregatory, do
których karteczki prowadzą. Żeby dowiedzieć się, ile waży wszystko, idź za
każdą karteczką i zważ każdy segregator raz, nawet jeśli wskazuje na niego
kilka karteczek. Nawet pusty segregator ma okładkę, tak jak nawet pusty
`object()` ma niezerowy rozmiar.

**Po co to.** Suma `sys.getsizeof` po elementach kontenera może się mylić w
obie strony: pomija sam kontener i wszystko, co zagnieżdżone głębiej, a
obiekt, na który wskazuje kilka elementów, liczy kilka razy. Poprawne
oszacowanie rekurencyjne liczy raz każdy odrębny obiekt, również kontener.
Nawet wtedy to rozmiar grafu obiektów — nie liczba bajtów, które zwolniłoby
jego usunięcie, ani RSS procesu. Dla małych obiektów wynik to głównie narzut
nagłówka, nie „użyteczne" dane; ten narzut to prawdziwy koszt, a nie błąd
pomiaru. W `app/images.py::THUMBNAIL_CACHE` (`dict[tuple[str, int], bytes]`)
każdy klucz to krotka `(image_id, size)`: krotka, string `image_id` i int
`size` to osobne obiekty z własnymi nagłówkami (niektóre mogą być
współdzielone — CPython trzyma np. jedną kopię każdego małego inta od −5 do
256). Wartość to `bytes` — zakodowana miniatura JPEG; jej długość zależy od
obrazu i żądanego rozmiaru. Żeby sprawdzić, skąd bierze się pamięć cache, nie
sumujesz `getsizeof` ręcznie po tysiącach wpisów — używasz `tracemalloc` (w
ćwiczeniu 07 implementujesz z nim `app/profiling.py::get_memory_snapshot`).
`tracemalloc` zapisuje każdy śledzony blok pamięci razem z miejscem w kodzie
(plik+linia), które go zaalokowało, i potrafi grupować bloki według tej linii
— więc śledzone alokacje miniatur widać jako kilka linii alokacji, a nie
tysiące obiektów. Te bloki nie są listą wpisów cache, a profil nie wskazuje,
kto je trzyma. Uwaga: tracemalloc
wskazuje linię, w której blok pamięci z tymi bajtami został **zaalokowany**
(albo ostatnio zmienił rozmiar), a nie linię, w której bajty
trafiły do cache — w `get_thumbnail` dane miniatur są zwykle przypisane do
`data = buf.getvalue()`. Liczba bloków z tej linii (`count`) to wskazówka, jak
rośnie cache, a nie liczba jego wpisów: bloki nie muszą odpowiadać wpisom
jeden do jednego (`00-teoria.md`), a widać tylko alokacje wykonane po
włączeniu śledzenia. Liczbę wpisów sprawdź wprost: `len(THUMBNAIL_CACHE)`.

**Częsta pomyłka.** „`sys.getsizeof(THUMBNAIL_CACHE)` powie mi, ile pamięci
zajmuje cały cache miniatur." Nie — to zwróci tylko rozmiar samej struktury
słownika (tablicy hashującej), bez kluczy i wartości `bytes` przechowywanych w
nim, które w tym przypadku są zdecydowanie większą częścią. Suma rekurencyjna
(każdy odrębny obiekt raz) jest bliżej, ale wciąż pomija własny narzut
alokatorów (patrz pymalloc i areny w `00-teoria.md`) i nie jest RSS.

---

## Dlaczego cache bez limitu rośnie bez ograniczeń

**Definicja.** Cache bez mechanizmu ewikcji (usuwania wpisów) — bez limitu
pojemności (maxsize) z ewikcją, bez TTL (czasu wygaśnięcia), który faktycznie
usuwa wygasłe wpisy, bez niczego podobnego — rośnie tak długo, jak długo
napływają nowe, różne klucze. Jego wpisy to ŻYWE referencje trzymane przez
kontener, który sam jest globalny i żyje przez cały czas trwania procesu:
dopóki wpis jest w słowniku, jego wartość jest osiągalna z globalnego
korzenia, więc jej refcount nie może samoistnie spaść do zera. GC też nic tu
nie zrobi: zbiera tylko obiekty, które przestały być osiągalne, a te są
osiągalne przez zwyczajną, żywą referencję z globalnego słownika.

**Intuicja.** W tym samym biurze tablica spraw w toku jest globalnym
korzeniem, a kierownik biura — garbage collectorem. Globalna nazwa słownika
na poziomie modułu to karteczka przypięta do tej tablicy na cały czas działania
biura; prowadzi do segregatora z przegródkami, czyli do samego słownika. Dla każdego nowego klucza urzędnik dokłada nową
przegródkę, dla klucza, który już jest, korzysta z istniejącej, i nikt nigdy
nie wyjmuje przegródek. Na obchodzie kierownik zaczyna od tablicy, idzie za
karteczką do segregatora i dochodzi do każdej przegródki — więc wszystko jest
osiągalne i nic nie trafia do archiwum. „Już nam niepotrzebne" to nie to samo
co „nieosiągalne dla kierownika": przegródki, o które nikt już nie zapyta,
wciąż zajmują miejsce.

**Po co to.** To dokładny mechanizm wady W1 w `app/images.py::THUMBNAIL_CACHE`.
Klucz to `(image_id, size)`. Loadgen przy starcie wgrywa pulę obrazów
(domyślnie 100), a potem wysyła `GET /images/{id}/thumbnail?size=N` z losowym
ID z tej puli i losowym rozmiarem z zakresu 32–384 — ok. 35 tys. możliwych
kombinacji na przebieg (scenariusz `thumbnails` z domyślną pulą). Każdy
klucz, którego jeszcze nie było, dokłada jeden wpis, gdy uda się wygenerować
dla niego miniaturę, powtórzony klucz jest obsługiwany z cache, a nic nie jest
usuwane. Generator losuje ze zwracaniem: gdy w cache jest mało kluczy z tej
puli, łatwo wylosować nowy; w miarę zapełniania przestrzeni kluczy rośnie
szansa powtórzenia. Kolejne uruchomienie generatora wgrywa świeżą pulę ID;
każdy nowy klucz z tej puli dokłada jeden wpis, gdy uda się wygenerować dla
niego miniaturę.

Jak to zobaczyć: RSS mierz osobno — to pamięć rezydentna procesu, a nie
rozmiar żywych obiektów Pythona. Włącz śledzenie przed ruchem i porównaj
migawki `tracemalloc` (`GET /debug/memory`, ćwiczenie 07) z odpowiadających
sobie faz: gdy powstają i pozostają w pamięci nowe miniatury, migawki mogą
pokazać wzrost łącznego rozmiaru żywych śledzonych alokacji przypisanych do
linii w `images.py`; liczbę wpisów sprawdź osobno.
`memray flamegraph --leaks` (raport generowany z
pliku nagrania `memray run`) pokazuje, skąd pochodzą śledzone bloki, które
powstały w trakcie nagrania i nie zostały zwolnione przed jego końcem — mogą
być wśród nich dane miniatur zaalokowane w trakcie nagrania i wciąż trzymane
przez cache na jego końcu. Jeden taki wykres pokazuje stan na końcu nagrania,
nie trend i nie referencję, która trzyma blok (szerokość ramki to pamięć, nie
czas).

Naprawa (ćwiczenie 08) to limit pojemności z ewikcją — np.
`functools.lru_cache` z `maxsize` (ewikcja LRU: gdy cache jest pełny, usuwany
jest najdawniej używany wpis) albo własny cache, który ogranicza liczbę wpisów
(sam TTL ogranicza wiek wpisów, nie ich liczbę). Ewikcja usuwa referencję
cache; miniatura zostaje zwolniona, gdy nie ma do niej żadnej innej silnej
referencji (np. odpowiedzi, która jeszcze jest wysyłana). Zwolniona pamięć
wraca do alokatora, który może jej użyć ponownie — niekoniecznie do systemu
operacyjnego (przy domyślnym alokatorze żądania powyżej 512 B, np. bufory
wielokilobajtowych miniatur, trafiają do alokatora systemowego; pamięć dla
małych obiektów, np. krotek kluczy, zwykle pochodzi z aren pymalloc; patrz
`00-teoria.md`).
Limit ogranicza liczbę wpisów, a nie ich bajty ani resztę pamięci procesu,
więc RSS mierz osobno: nie oczekuj, że wróci do wartości startowej; przy
porównywalnym ruchu sprawdź, czy jego wzrost się zatrzymuje — **płaskowyż**
RSS — i sprawdź wprost liczbę wpisów.

**Częsta pomyłka.** „Cache staje się problemem dopiero, gdy jest naprawdę
ogromny, więc małe repro w ćwiczeniu 08 nic nie pokaże." Nie chodzi o
bezwzględny rozmiar, tylko o TREND — ale tylko wtedy, gdy ruch faktycznie
dokłada nowe klucze. Nasz loadgen losuje spośród wielu możliwych kluczy
(każdy obraz z puli × rozmiary 32–384), więc świeży przebieg może dodać wiele
wpisów; w ćwiczeniu 08 sprawdź wprost liczbę wpisów. Gdyby ruch prosił w kółko
o te same 10 miniatur, mógłby dodać najwyżej 10 nowych wpisów i ten sam kod
nie „wyciekałby" wcale. Po naprawie liczba wpisów nie przekroczy ustawionego
limitu. Przy porównywalnym ruchu mierz RSS osobno i sprawdź, czy się
wypłaszcza (płaskowyż), zamiast oczekiwać powrotu do startu; RSS zależy też od
rozmiaru wpisów i od reszty procesu.

---

## Cache, wyciek, zaległa praca — trzy rzeczy, które rosną

**Definicja.** Trzy różne mechanizmy dają ten sam objaw (rosnąca pamięć), a
leczy się je zupełnie inaczej. Mogą też występować jednocześnie:

| | co rośnie | od czego zależy wzrost | po limicie / po ustaniu ruchu | typowy dowód |
|---|---|---|---|---|
| **cache bez limitu** (nasze W1) | liczba wpisów | liczba *różnych kluczy* | z limitem — liczba wpisów nie przekracza limitu (wypłaszczenie RSS sprawdź osobno) | liczba wpisów (`len(cache)`) idzie za liczbą różnych kluczy; powtórzone klucze nic nie dokładają |
| **prawdziwy wyciek** (zapomniana referencja: rejestr/nasłuchujący; albo pamięć natywna w rozszerzeniu C) | liczba żywych obiektów (albo pamięć natywna) | ilość wykonanej pracy, także identycznych żądań | nie spada | liczba żywych obiektów (albo niezwolnionych alokacji natywnych) jest większa po każdej zakończonej porcji identycznej pracy, gdy nic nie czeka w kolejce |
| **zaległa praca** (backlog, kolejka) | kolejka zadań/połączeń | napływ szybszy niż obsługa | kolejka opróżnia się, gdy ruch ustaje (RSS nie musi spaść) | długość kolejki rośnie razem z latencją |

**Intuicja.** To samo biuro, trzy sposoby, w jakie rośnie stos. Cache to
segregator z przegródkami: rośnie tylko, gdy przychodzi nowy klucz, więc
powtarzanie tych samych żądań niczego nie dokłada. Wyciek to lista rozsyłkowa
przypięta do tablicy: po każdym zakończonym zleceniu urzędnik dopisuje do niej
segregator tego zlecenia i nikt go nigdy nie skreśla — lista rośnie z każdym
zleceniem, także identycznym, i nie maleje, gdy praca ustaje. Zaległa praca to
tacka „do załatwienia": sprawy przychodzą szybciej, niż urzędnicy je
załatwiają, a tacka opróżnia się, gdy przestają przychodzić.

**Po co to.** Przy kontrolowanym ruchu sprawdź każdy sygnał osobno. Jeśli
liczba wpisów idzie za różnymi kluczami i przestaje rosnąć, gdy klucze się
powtarzają — badaj cache (naprawa: limit i ewikcja, ćwiczenie 8). Jeśli
kolejka rośnie, gdy napływ przewyższa obsługę, i opróżnia się po ustaniu
napływu — to zaległa praca; profil pamięci może pokazać, gdzie zaalokowano
zalegające obiekty, ale nie kto je trzyma ani dlaczego — trzeba mierzyć
kolejkę i przepustowość. Jeśli liczba żywych obiektów (albo niezwolnionych
alokacji natywnych) rośnie z każdą zakończoną porcją powtarzanej pracy, a
kolejka jest pusta — szukaj, kto je trzyma (albo zbadaj alokacje natywne).
Powtarzanie tych samych żądań to przydatna wskazówka, a nie sam werdykt:
identyczne żądania też mogą zasilać kolejkę szybciej, niż jest obsługiwana, a
wyciek może siedzieć na ścieżce, której twoje żądania nie odwiedzają. W
pixelforge masz dwa pierwsze przypadki: cache bez limitu (W1, ćwiczenie 8) i
prawdziwy wyciek (W1b, ćwiczenie 9: graf budowany per żądanie i zarejestrowany
w globalnej szynie zdarzeń); zaległą pracę rozpoznawaj z opisu.

**Typowe źródła wycieków w Pythonie** (ten sam mechanizm: żywa ścieżka
referencji z globalnego korzenia do obiektów, których program już nie
potrzebuje): rejestry i listy nasłuchujących (szyny zdarzeń, sygnały, metryki)
bez wyrejestrowania; metody związane i domknięcia wstawione do globalnej listy
(metoda związana trzyma `self`, domknięcie — przechwycone zmienne);
`functools.lru_cache` na metodzie (klucz zawiera `self`, więc cache utrzymuje
instancje przy życiu — problem, gdy powinny zniknąć wcześniej); handlery
logowania dodawane przy każdym żądaniu; obiekty budowane per żądanie i
rejestrowane globalnie. Narzędzie do pytania „kto trzyma?":
`gc.get_referrers` — zwraca bezpośrednio odwołujące się obiekty spośród
kontenerów śledzonych przez GC; to pomoc w badaniu, nie pełny graf referencji.

**Częsta pomyłka.** „Pamięć rośnie, więc to wyciek." Sam wzrost nie mówi,
który to mechanizm — z zewnątrz prawdziwy wyciek, cache bez limitu i zaległa
praca wyglądają tak samo. A „naprawa wycieku" przez restart procesu co
godzinę ukrywa problem zamiast go rozwiązać.

---

## „Memory leak" w sensie C vs w sensie Pythona

**Definicja.** W językach bez automatycznego zarządzania pamięcią (C, C++)
klasyczny przykład „wycieku pamięci" to: zaalokowano pamięć (`malloc`), nikt
nigdy nie wywołał zwolnienia (`free`), a wskaźnik do niej zginął — program nie
może już dotrzeć do bloku, a blok pozostaje zaalokowany do końca procesu. W
kodzie Pythona „wyciek pamięci" oznacza zwykle coś innego: niezamierzoną
retencję. Pamięć NIE jest zgubiona w sensie technicznym — wciąż istnieje żywa
ścieżka referencji do obiektów, których program już nie potrzebuje, i można by
ją usunąć — ale nikt tego nie robi, więc obiekty nigdy nie osiągają
refcount=0 i nigdy nie są zwalniane. To nie jest błąd zarządzania pamięcią na
poziomie alokator/system — to błąd logiki programu: ktoś zapomniał usunąć
referencję albo nie ograniczył struktury, która je trzyma. W szerokim,
potocznym znaczeniu („ktoś gdzieś trzyma referencję dłużej niż powinien",
`00-teoria.md`) obejmuje to także cache bez limitu, jak W1; w wąskim
znaczeniu z poprzedniej sekcji W1 to cache, a prawdziwy wyciek to W1b.

**Intuicja.** Wyciek w stylu C to pudło, które rozszerzenie C wzięło z
magazynu budynku — spoza spisu kierownika biura — a potem zgubiło jedyną
kartkę z numerem regału. Nikt go nie znajdzie, kierownik nawet nie wie, że
istnieje, i pudło stoi, dopóki biuro się nie zamknie (proces się nie skończy);
znajdzie je dopiero inwentaryzacja magazynu (narzędzia działające na poziomie
`malloc`/`free`). Wyciek w stylu Pythona to segregator, do którego wciąż
prowadzi karteczka z tablicy (ścieżka referencji z globalnego korzenia):
kierownik dochodzi do niego przy każdym obchodzie, więc nie wolno go zabrać.
Ktoś MÓGŁBY zdjąć karteczkę — ale nikt tego nie robi, bo program nigdy nie
mówi „już tego nie potrzebuję".

**Po co to.** To rozróżnienie zmienia strategię diagnozy i naprawy.
Diagnozowanie wycieku w stylu C wymaga narzędzi śledzących alokacje/zwolnienia
na poziomie `malloc`/`free` (Valgrind i podobne, poza zakresem tego kursu).
Czysto pythonowy kod rzadko powoduje tego typu wyciek, bo pamięcią obiektów
Pythona zarządza interpreter — ale rozszerzenia C mogą. Diagnozowanie wycieku
w stylu Pythona (i cache bez limitu, jak W1) polega na pytaniu: **„kto trzyma
referencję i dlaczego nie została usunięta?"** — odpowiedź zwykle leży w
strukturze danych (globalny słownik, lista, rejestr, cache) bez mechanizmu
czyszczenia. Narzędzia działają w dwóch krokach: najpierw coś, co pokazuje
żywe alokacje przypisane do miejsca w kodzie w czasie (migawki `tracemalloc`
wykonane w odpowiadających sobie fazach obciążenia, porównywalne nagrania
`memray`) — mówi, *kto zaalokował* to, co przybywa; potem `gc.get_referrers`,
żeby ustalić, *kto trzyma*. Nie debugger pamięci niskiego poziomu. Naprawa to
zwykle jakaś forma: (1) jawne `del`/nadpisanie referencji albo wyrejestrowanie
z globalnego rejestru, (2) ograniczenie rozmiaru struktury (limit z ewikcją —
jak w naprawie W1), (3) słabe referencje (`weakref`) tam, gdzie żywotność
obiektu ma podążać za czymś innym, nie za samym faktem bycia w cache'u.

**Częsta pomyłka.** „Mam GC, więc wyciek pamięci w Pythonie jest
niemożliwy." Odwrotnie — cykliczny GC (generacyjny w kursowym CPythonie
3.14.10; inne wersje w `00-teoria.md`) istnieje po to, żeby zbierać CYKLE
referencji, które przestały być osiągalne (obiekty odwołujące się do siebie
nawzajem, do których nie prowadzi już żadna żywa ścieżka od korzenia).
Rozstrzyga osiągalność, a nie obecność cyklu: CPython nie zwolni obiektu
osiągalnego, niezależnie od tego, czy jest w cyklu. „Żywy słownik globalny bez
ewikcji" trzyma swoje wpisy przez najzwyklejszą w świecie, ważną, żywą
referencję z korzenia (globalnej przestrzeni nazw modułu) do danych. GC nigdy
nie zwolni takiego wpisu, bo z jego perspektywy wszystko jest poprawne: obiekt
JEST wciąż osiągalny, po prostu program nigdy nie zdecydował się przestać go
używać.

---

## Jak to się łączy (mapa)

```
sys.getsizeof(obj) ── płytki rozmiar SAMEGO obiektu (nagłówek + dane bezpośrednie
        │              + narzut GC dla typów zarządzanych przez GC)
        │              NIE przechodzi po referencjach do zawartości kontenera
        │
        ├─ skąd pochodzi pamięć: tracemalloc (ćw. 07) / memray
        └─ ile jest rezydentne: RSS (mierzone osobno)

THUMBNAIL_CACHE bez limitu (W1)
        │
        ├─ każdy wpis = żywa referencja z globalnego słownika
        ├─ osiągalny z globalnego korzenia → refcount nigdy nie spada do zera samoistnie
        ├─ GC nie pomoże (zwalnia tylko to, co nieosiągalne)
        │
        └─ cache, nie prawdziwy wyciek; „wyciek" tylko w szerokim sensie
           Pythona: pamięć TECHNICZNIE osiągalna, ale nikt referencji nie usuwa
           (≠ zgubiony wskaźnik jak w C; prawdziwy wyciek w tym kursie to W1b)

Naprawa: limit + ewikcja → ograniczona liczba wpisów → usunięty wpis traci
         referencję cache → zwolnienie, gdy nie ma innej referencji → alokator
         może użyć pamięci ponownie → RSS mierz osobno: szukaj płaskowyżu,
         nie spadku (patrz 00-teoria)
```

Teraz przejdź do `07.md` (ćwiczenie: `tracemalloc` i `GET /debug/memory`).

---
