# ex11 — hint 1: Kierunek

Tryb profilera (cpu albo wall) wybiera się **raz, przy starcie procesu** —
ponowne `pyroscope.configure()` przy działającym agencie jest odrzucane
(zwraca `False`) i niczego nie zmienia (sprawdzone na `pyroscope-io` 1.4.0). Dlatego `init_profiling` dostaje
parametr `wall`, a przełączasz tryb **restartem** z `PYROSCOPE_WALL=1`.

Osobno: wada W6 to tymczasowe, blokujące `time.sleep(2)` w funkcji `async def`
w `app/main.py`. Jej skutek zmierz czasem odpowiedzi trywialnego `/health`
uruchomionego równolegle.
