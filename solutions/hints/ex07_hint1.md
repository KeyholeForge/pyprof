# ex07 — hint 1: Kierunek

`tracemalloc` to moduł stdlib — nie instalujesz niczego dodatkowego.
Musisz go URUCHOMIĆ (`start()`) zanim będzie mógł cokolwiek pokazać, a
potem zrobić `snapshot()`, żeby zapytać o stan. Pierwsze zapytanie do
`/debug/memory` na świeżym procesie może więc zwrócić pustą listę (i `note`) —
to znaczy, że właśnie włączyło śledzenie. Wygeneruj ruch i zapytaj ponownie.
