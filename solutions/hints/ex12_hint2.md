# ex12 — hint 2: Which API/tool

In `lifespan`: `app.state.http_client = httpx.AsyncClient()` before `yield`,
`await app.state.http_client.aclose()` after `yield` (preferably in `finally`). In
`app/fetch.py`: `fetch_one(client, url)` and `fetch_batch(client, urls)` take
`client` as the **first** parameter instead of `async with httpx.AsyncClient() as client:`.
Endpoints get the client through `request: Request`
(`from fastapi import Request`) → `request.app.state.http_client`.

The server-side connection counter: in the third line of `/nginx_status` the first
number is `accepts` (TCP connections), the third is `requests`. Measure the
increase of both over a series of fetches, with no other traffic to `origin`.
Both are server totals. A status read adds one connection and one request. A
health check of the container cancels out in the difference if its connection
and request are both counted in the same interval. The readings are not
atomic, and a failed check can leave a connection without a request, so with
health checks running the difference gives an estimate, not an exact
application connection count. For N successful fetches, each sending one
request to `origin`: estimated application connections to `origin` =
N − (increase in `requests` − increase in `accepts`).
