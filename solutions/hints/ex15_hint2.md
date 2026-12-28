# ex15 — hint 2: Które API/narzędzie

W UI Pyroscope (2.4.2) wybierz serwis `pixelforge`, typ `process_cpu` → `cpu` i
wpisz w polu zapytania selektor z tagiem, np.
`{service_name="pixelforge",tryb="cpu",version="v1-regressed"}`; widok
**Top Table**, sortowanie po Self. Dwa zapytania = dwie wersje. Zawsze dopisuj
`tryb`, inaczej zapytanie może mieszać próbki cpu i wall. Jeśli zapytanie nic nie
zwraca, sprawdź wartość `version`, `tryb` i okno czasu i odczekaj ok. 20 s po
ruchu.

API: `GET http://127.0.0.1:4040/pyroscope/render?query=…&from=…&until=…&format=json`
(`from`/`until` w milisekundach; dla obu wersji ten sam zakres); w odpowiedzi
`flamebearer.names`/`levels`/`numTicks`. Odpowiedź z `numTicks` równym 0 oznacza
brak próbek, a nie udział zero.
