# solutions/ex16_odpowiedzi.md — klucz odpowiedzi finałowego challenge'u

Otwórz TEN plik dopiero PO zapisaniu własnej diagnozy w
`profiles/ex16_diagnosis.md` (ćwiczenie 16, krok 8). Poniżej cztery wady
przywrócone naraz (W1, W2, W3, W6-rzadkie), każda w schemacie: **objaw → ślad →
przyczyna → naprawa** — z liczbami z pomiaru ŁĄCZNEGO (macOS, Python 3.14,
`pyroscope-io` 1.4.0, origin z opóźnieniem 25 ms; Twoje liczby będą inne —
porównuj rzędy wielkości i wzorce, nie wartości).

## Obraz całości (faza A: `--scenario final`, 90 s, c=8, tryb wall)

| | wady (W1 W2 W3 W6) | wszystko naprawione |
|---|---|---|
| żądania w 90 s | ok. 4 400–5 100 (u mnie 5 065) | ok. 45 400 |
| latencja p50 / p95 / max | 5,9 ms / **843 ms** / 2,6 s | 5,5 ms / 57,5 ms / — |
| nginx: połączenia / żądania | **3 587 / 3 587** | 885 / 31 149 |
| RSS po biegu | 240–270 MB | 317 MB |

(Kolumna „naprawione" — pomiar z przygotowania kursu, inna sesja, ten sam scenariusz
i czas; rozbicie żądań w kolumnie „wady": filters 753, fetch 1 269, thumbnails 2 075,
upload 732, reports 236 żądań. Wartości czujnika `/health` tu nie podaję: czujnik z
kroku 5 zmienił się od mojego przebiegu. Naprawiona aplikacja skończyła z wyższym RSS,
po ok. ×9 większej liczbie żądań: pojedynczy odczyt RSS po biegu nie pokazuje wycieku —
pokazuje go wzrost między seriami fazy B.) Przepustowość rośnie ok. ×9 po naprawie
wszystkiego. To łączny efekt wad: usunięcie samej W2 albo samej W6 dało w teście
izolującym niżej tylko ×1,3–1,5.

---

## Wada 1: W2 — naiwny filtr CPU (sepia)

- **Objaw:** ogon latencji — p95 ≈ 0,84 s przy medianie ≈ 6 ms (loadgen podaje jeden
  rozkład dla wszystkich żądań, więc sam ogon nie mówi, które żądania go tworzą).
- **Ślad:** Pyroscope, `endpoint=filter`: w trybie **wall** funkcja `_sepia_naive`
  ma ok. **83 %** próbek własnych, w trybie **cpu** ok. **99 %** (`GaussianBlur.filter` ok.
  7 % w wall). Widać ją w obu trybach, bo to praca na procesorze (`filter` to
  endpoint `def`, działa w wątku puli, więc tag jest wiarygodny). Wniosek bez
  czytania kodu: funkcja z podwójną pętlą po pikselach.
- **Przyczyna:** `_sepia_naive` liczy sepię piksel po pikselu w czystym Pythonie
  (miliony iteracji interpretera) zamiast zwektoryzowanej operacji Pillow.
- **Naprawa:** `img.convert("RGB", matrix=SEPIA_MATRIX)` — `solutions/filters_fragmenty.py`
  (ćwiczenie 5). Sepia 730 ms → 15 ms (ok. ×49) na największym obrazie.
- **Pułapka:** pętla w czystym Pythonie trzyma GIL, więc wątki liczące sepię mogą
  też opóźniać `GET /health` (patrz „test izolujący" niżej) — u mnie bez W6 (W1, W2
  i W3 przywrócone) ogon `/health` był mniej więcej taki jak w finale.

## Wada 2: W6 — rzadka blokada pętli zdarzeń w handlerze async

- **Objaw:** w zdrowej aplikacji `/health` odpowiada w ms; tu jest skokowo
  opóźniany (z W6 i bez W2 ogon nadal był, patrz test izolujący), a przepustowość
  spada o ok. ¼ (w 45 s: 2 503 zamiast 3 323 żądań bez W6).
- **Ślad:** Pyroscope, **tryb wall**, `endpoint=fetch`: ramka **`fetch_image`** ma
  ok. **36 %** próbek *własnych* (self) — samo `time.sleep` nie ma osobnej ramki, bo
  to funkcja w C, więc czas liczy się w funkcji, która je wywołała. W **trybie cpu**
  ta ramka **nie ma widocznego czasu własnego** (self) — co najwyżej występuje jako rodzic
  innych ramek: wątek spał, nie liczył. Ta różnica *wall ↔ cpu* jest sygnałem
  rozstrzygającym — nie wygląd `/health`. Pułapka: tag `endpoint=fetch` w `async
  def` jest per wątek pętli, więc obok `fetch_image` widać `KqueueSelector.select`
  (ok. 19 %; na Linuksie `EpollSelector.select`), `_path_stat`,
  `create_default_context` (cudze ramki), a profil całego
  serwisu zdominuje `Condition.wait` (ok. 71 %).
- **Przyczyna:** `time.sleep(0.3)` w ok. 10 % wywołań `fetch_image` (`async def`) —
  blokuje wątek pętli, więc *wszystkie* współbieżne żądania czekają.
- **Naprawa:** usunąć blokadę; gdy trzeba opóźnienia — `await asyncio.sleep(...)`, gdy
  trzeba wywołać blokujące API — `await asyncio.to_thread(...)` (ćwiczenie 11).

## Wada 3: W3 — nowy klient TCP per żądanie + sekwencyjny fan-out

- **Objaw:** `POST /images/fetch` i zwłaszcza `fetch-batch` wolne względem sieci do
  `origin`; w profilu cpu prawie nic.
- **Ślad (kolejność wskazań):** (1) **`nginx_status`: przyrost `accepts` = przyrost
  `requests`** (u mnie 3 587 / 3 587: każde żądanie to nowe połączenie; licznik
  obejmuje też healthcheck Dockera i Twoje odczyty, każdy z nich to jedno połączenie
  z jednym żądaniem), wobec 885 / 31 149 po naprawie; (2) profil **wall**:
  `create_default_context` ok. **11 %** próbek `endpoint=fetch` i ok. **14 %**
  `fetch-batch` — budowa klienta HTTP (kontekst SSL) przy każdym żądaniu; w cpu ślad
  jest znikomy (< 1–3 %): wczytanie certyfikatów CA działa w C ze zwolnionym GIL, a
  tryb cpu próbkuje tylko wątki trzymające GIL; (3) opcjonalny, osobny pomiar czasu,
  jak w ćwiczeniach 12–13 (loadgen w fazie A nie mierzy pojedynczych pobrań): tam
  pojedynczy fetch trwał ok. 70 ms zamiast ok. 31 ms, a batch 8 URL-i ok. 0,9 s
  zamiast ok. 45 ms (w ćwiczeniu 13, ze współdzielonym klientem, hak `trace` pokazał
  start żądań jedno po drugim, co ok. 30 ms, zamiast naraz). Nie szukaj „długiego
  płaskiego odcinka w I/O": żądanie zawieszone na `await` nie jest na stosie żadnego
  wątku, więc profil pokaże najwyżej pętlę zdarzeń czekającą w selektorze, a nie to,
  które żądanie czeka.
- **Przyczyna:** `app/fetch.py` tworzy `async with httpx.AsyncClient() as client:` przy
  KAŻDYM `fetch_one` (nowe połączenie TCP, nowy SSLContext) ORAZ `fetch_batch` pobiera
  URL-e w pętli `for` zamiast równolegle.
- **Naprawa:** współdzielony `httpx.AsyncClient` w `app.state` (ćwiczenie 12) i
  `asyncio.gather` w `fetch_batch` (ćwiczenie 13) — `solutions/fetch_fragmenty.py`.

## Wada 4: W1 — cache miniatur bez limitu (rosnący cache)

> Uwaga o W1b (ćwiczenie 9). Przywrócone pliki z `main` zawierają też prawdziwy wyciek
> W1b (potok budowany per żądanie), ale **nie wchodzi on do finału**: scenariusz `final`
> nie woła `/pipeline`, a dołożenie go nie dałoby odróżnialnego sygnału. Pomiar:
> 2000 żądań potoku ≈ +65 MB RSS (≈ 32 KB na żądanie), więc przy udziale kilku
> procent z ok. 4,4–5,1 tys. żądań fazy A byłoby to mniej niż 10 MB na tle RSS
> 240–270 MB (ten sam powód, dla którego W1 jest niewidoczna w fazie A). W fazie
> pamięciowej B zostaje W1 (miniatury), bo ma wyraźny, osobny sygnał, a W1b ćwiczysz
> w całości w ćwiczeniu 9.

- **Objaw:** w fazie A (ruch mieszany) **praktycznie niewidoczny** — 2 075 miniatur w
  90 s to ok. 15 MB w cache, na tle RSS 240–270 MB całego procesu.
  Dopiero **faza B** (osobny ruch `thumbnails`, duża przestrzeń kluczy) pokazuje
  wzrost: RSS **66 → 364 → 510 → 653 MB** po kolejnych 20 s (po naprawie, po każdych
  20 s: ok. 237 → 226 → 221 MB, płaskowyż). O wadzie świadczy wzrost z serii na
  serię, nie skok po pierwszej serii.
- **Ślad:** (1) `ps`/RSS rośnie monotonicznie w fazie B; (2) `tracemalloc`
  (`PIXELFORGE_TRACEMALLOC=1`, `GET /debug/memory`):
  linia **`app/images.py:90`** (`data = buf.getvalue()` w `get_thumbnail`) — `count`
  rośnie 16,9 k → 34 k → 51,6 k (po naprawie ok. 200); (3) memray `--leaks`, w
  osobnym przebiegu: `images.py:90 get_thumbnail` ok. 113 MB (inny przebieg niż serie
  RSS, więc nie porównuj tych dwóch liczb). To **miejsce alokacji**, nie przypisania
  do słownika — tracemalloc pokazuje, gdzie bajty powstały.
- **Przyczyna:** `THUMBNAIL_CACHE` to zwykły `dict` bez limitu — każda nowa para
  `(image_id, size)` dokłada wpis, którego nic nie usuwa. To *niekończący się cache*
  (rośnie z liczbą unikalnych kluczy; każde uruchomienie loadgenu wgrywa nową pulę
  100 obrazów, więc każda seria przynosi nowe klucze), nie wyciek z zagubionej
  referencji.
- **Naprawa:** cache z evikcją LRU (`OrderedDict`, limit 200) —
  `solutions/images_fragmenty.py` (ćwiczenie 8).

---

## Test izolujący: skąd ogon `/health`?

Ogon `/health` ma tu **więcej niż jedną możliwą przyczynę** — to nauka tego finału:
nie przypisuj objawu do jednej wady bez próby izolacji. Ten sam ruch (`final`, 45 s,
c=8, wall), jeden przebieg na stan:

| stan | żądania w 45 s | ogon `/health` wobec finału (mój przebieg) |
|---|---|---|
| W1 + W2 + W3, **bez W6** | 3 323 | mniej więcej taki sam |
| W1 + W3 + **W6**, bez W2 | 3 738 | mniejszy, ale nadal jest |
| W1 + W2 + W3 + W6 (finał) | 2 503 | (odniesienie) |

Bez W2 mniejszy ogon nadal jest, więc W2 nie jest jego jedyną przyczyną; W6 blokuje
pętlę zdarzeń na 0,3 s naraz (wada z ćwiczenia 11), a to opóźnia każde żądanie,
także `/health`. Bez W6 ogon jest mniej więcej taki jak w finale, więc w tym
przebiegu jego wielkość pochodzi od W2, a jeden przebieg na stan nie pokaże, czy W6
coś do niego dokłada. Sam ogon nie mówi, która wada jest obecna; rozstrzygają
profile: W2 widać w cpu i wall (`endpoint=filter`), W6 tylko w wall
(`endpoint=fetch`, `fetch_image`). (Wartości `/health` nie podaję: czujnik z kroku 5
zmienił się od mojego przebiegu. Żeby powtórzyć test, puść fazę A przez 45 s
z czujnikiem ograniczonym do 45 s (`SECONDS + 45`) dwa razy: raz ze wszystkimi
czterema wadami (odniesienie) i raz bez jednej z nich — np. bez dwóch linii W6
z kroku 3 — z restartem aplikacji przed każdym biegiem.)

---

## Rubryka samooceny

Wypełnij PO zakończeniu diagnozy — skopiuj ją do `profiles/ex16_rubryka.md` i wypełnij
tam (poza gitem, patrz ćwiczenie 16, krok 11):

1. **Źródło diagnozy** — dla każdej z 4 wad: czy doszedłeś do hipotezy przez
   narzędzie (profil wall/cpu, `nginx_status`, `/health`, RSS), czy w pewnym momencie
   zajrzałeś do kodu `app/` PRZED postawieniem hipotezy? Bądź szczery — to nie test.
2. **Dobór narzędzia** — dla każdej wady: czy od razu wiedziałeś, czy sięgasz po
   profil (blokada na wątku), czy po stoper/licznik (czekanie na `await`)?
3. **Liczba hipotez** — ile postawiłeś i odrzuciłeś PRZED trafieniem w przyczynę,
   per wada? (0 = trafiłeś za pierwszym razem)
4. **Izolacja** — czy któryś objaw (np. ogon `/health`) przypisałeś jednej wadzie, a
   okazał się mieć więcej niż jedną możliwą przyczynę? Jak to rozdzieliłeś (albo jak
   byś rozdzielił)?
5. **Co zrobiłbyś pierwsze następnym razem** — który krok diagnozy wykonałbyś jako
   PIERWSZY przy tym samym incydencie (np. „od razu porównałbym wall z cpu")?
6. **Wada niewidoczna w jednej fazie** — W1 nie było widać w fazie A. Co by się
   stało, gdybyś wyciągnął wniosek „pamięć jest w porządku" po samej fazie A?
