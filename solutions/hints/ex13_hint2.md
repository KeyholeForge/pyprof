# ex13 — hint 2: Które API/narzędzie

`asyncio.gather(*(coro(url) for url in urls))` — błąd jednego URL-a ma nie
kończyć błędem całego żądania batcha, więc złap `httpx.HTTPError` **wewnątrz**
pomocniczej korutyny (`_one`) i zwróć z niej `{"url": ..., "error": ...}`.
(Alternatywa: `return_exceptions=True` — wtedy każdy wyjątek, nie tylko
`httpx.HTTPError`, wraca na liście wyników, a na `{"url": ..., "error": ...}`
zamieniasz go sam.)

Hak `trace` w `httpx`: `client.get(url, extensions={"trace": funkcja_async})`;
funkcja dostaje `(nazwa_zdarzenia, info)`. Zdarzenie
`http11.send_request_headers.started` = moment, w którym żądanie faktycznie
wychodzi do serwera.
