# ex12 — hint 2: Które API/narzędzie

W `lifespan`: `app.state.http_client = httpx.AsyncClient()` przed `yield`,
`await app.state.http_client.aclose()` po `yield` (najlepiej w `finally`). W
`app/fetch.py`: `fetch_one(client, url)` i `fetch_batch(client, urls)` przyjmują
`client` jako **pierwszy** parametr zamiast `async with httpx.AsyncClient() as client:`.
Endpointy dostają klienta przez `request: Request`
(`from fastapi import Request`) → `request.app.state.http_client`.

Licznik połączeń po stronie serwera: w trzecim wierszu `/nginx_status` pierwsza
liczba to `accepts` (połączenia TCP), trzecia to `requests`. Zmierz przyrost
obu w serii pobrań, bez innego ruchu do `origin`. Oba to sumy serwera. Odczyt statusu dodaje jedno połączenie i jedno żądanie.
Healthcheck kontenera znosi się w różnicy, jeśli jego połączenie i żądanie
zostaną policzone w tym samym oknie. Odczyty nie są atomowe, a nieudany
healthcheck może zostawić połączenie bez żądania. Przy włączonym healthchecku
różnica daje więc oszacowanie, a nie dokładną liczbę połączeń aplikacji. Dla
N udanych pobrań, z których każde wysyła do `origin` jedno żądanie: szacowana
liczba połączeń aplikacji do `origin` =
N − (przyrost `requests` − przyrost `accepts`).
