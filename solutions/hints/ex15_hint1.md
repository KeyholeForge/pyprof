# ex15 — hint 1: Kierunek

Dodaj klucz `version` do słownika `tags` przekazywanego do `init_profiling` w
`app/main.py` (`lifespan`). Wartość zmieniaj między kolejnymi, **osobnymi**
uruchomieniami aplikacji (restart!): ponowne `configure()` w działającym procesie
jest odrzucane, więc statyczne tagi się nie zmieniają. Przed każdym przebiegiem
zatrzymaj aplikację i wyczyść uploady. Między przebiegami cofnij/przywróć jedną
naprawę (sepię). Każdy przebieg, który chcesz zobaczyć osobno, potrzebuje własnej
wartości: przebiegi z tą samą wartością sumują się w jednym zapytaniu. Parę, którą
porównujesz, zapisz w notatce w dwóch wierszach: `Before version: …` i
`After version: …` (checker je czyta).
