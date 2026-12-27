# ex12 — hint 3: Pseudocode / ready-made command

```python
# app/main.py, lifespan:
app.state.http_client = httpx.AsyncClient()
try:
    yield
finally:
    await app.state.http_client.aclose()

# endpoint (signature: from fastapi import Request):
async def fetch_image(body: FetchRequest, request: Request) -> dict:
    ...
    return await fetch.fetch_one(request.app.state.http_client, body.url)

# the same for /images/fetch-batch:
#   results = await fetch.fetch_batch(request.app.state.http_client, body.urls)

# app/fetch.py: fetch_batch keeps its sequential loop (exercise 13 changes it),
# it only passes the client on:
async def fetch_batch(client: httpx.AsyncClient, urls: list[str]) -> list[dict]:
    results: list[dict] = []
    for url in urls:
        try:
            results.append(await fetch_one(client, url))
        except httpx.HTTPError as exc:
            results.append({"url": url, "error": str(exc)})
    return results
```

The columns are `accepts`, `handled`, `requests`. Use the read only if curl
reports no error and the command prints three numbers.

```bash
curl -fsS http://127.0.0.1:8041/nginx_status | sed -n 3p
```

The client part of the solution: `solutions/fetch_snippets.py` (its
`fetch_batch` with `asyncio.gather` is the fix of exercise 13).
