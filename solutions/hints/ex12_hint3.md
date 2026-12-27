# ex12 — hint 3: Pseudokod / gotowa komenda

```python
# app/main.py, lifespan:
app.state.http_client = httpx.AsyncClient()
try:
    yield
finally:
    await app.state.http_client.aclose()

# endpoint (sygnatura: from fastapi import Request):
async def fetch_image(body: FetchRequest, request: Request) -> dict:
    ...
    return await fetch.fetch_one(request.app.state.http_client, body.url)

# to samo dla /images/fetch-batch:
#   results = await fetch.fetch_batch(request.app.state.http_client, body.urls)

# app/fetch.py: fetch_batch zostaje z pętlą sekwencyjną (zmienia ją ćwiczenie 13),
# tylko przekazuje klienta dalej:
async def fetch_batch(client: httpx.AsyncClient, urls: list[str]) -> list[dict]:
    results: list[dict] = []
    for url in urls:
        try:
            results.append(await fetch_one(client, url))
        except httpx.HTTPError as exc:
            results.append({"url": url, "error": str(exc)})
    return results
```

Kolumny to `accepts`, `handled` i `requests`. Użyj odczytu tylko wtedy, gdy
curl nie zgłosi błędu, a polecenie wypisze trzy liczby.

```bash
curl -fsS http://127.0.0.1:8041/nginx_status | sed -n 3p
```

Część rozwiązania z klientem: `solutions/fetch_fragmenty.py` (jego
`fetch_batch` z `asyncio.gather` to naprawa z ćwiczenia 13).
