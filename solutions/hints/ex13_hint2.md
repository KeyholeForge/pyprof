# ex13 — hint 2: Which API/tool

`asyncio.gather(*(coro(url) for url in urls))` — the failure of one URL must not
fail the whole batch request, so catch `httpx.HTTPError` **inside** a helper
coroutine (`_one`) and return `{"url": ..., "error": ...}` from it. (An
alternative: `return_exceptions=True` — then every exception, not only
`httpx.HTTPError`, comes back in the list of results, and you turn it into
`{"url": ..., "error": ...}` yourself.)

The `trace` hook in `httpx`: `client.get(url, extensions={"trace": async_fn})`;
the function receives `(event_name, info)`. The event
`http11.send_request_headers.started` = the moment at which the request actually
goes out to the server.
