# ex07 — hint 2: Które API/narzędzie

`tracemalloc.is_tracing()` sprawdza, czy już działa. `tracemalloc.take_snapshot().statistics("lineno")`
zwraca listę posortowaną malejąco wg rozmiaru — każdy element ma `.size`,
`.count` i `.traceback[0]` (plik+linia miejsca alokacji: domyślnie tracemalloc
zapisuje tylko najnowszą ramkę).
