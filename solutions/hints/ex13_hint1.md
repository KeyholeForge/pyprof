# ex13 — hint 1: Kierunek

Zamiast pętli `for url in urls: await fetch_one(...)`, uruchom wszystkie
pobrania **naraz** przez `asyncio.gather` i poczekaj na komplet wyników jednym
`await`. Wady nie zobaczysz jako szerokiej ramki w profilu (zawieszonej
korutyny nie ma na stosie żadnego wątku) — dowodzisz jej **czasem** batcha
i kolejnością zdarzeń z haka `trace`.
