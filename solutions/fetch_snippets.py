"""solutions/fetch_snippets.py — the fixed version of image fetching (exercises 12-13, F3).

Two separate fixes, both shown below:
  1. A shared `httpx.AsyncClient` (lives in `app.state`, not created per
     request) — restores keep-alive and connection pooling (exercises 12-13).
  2. `fetch_batch` downloads the URLs IN PARALLEL through `asyncio.gather` instead of
     a sequential `for` loop (exercise 13).

This is NOT a file to swap in 1:1 (it touches main.py + fetch.py at once) — it shows
snippets to move over by hand.
"""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from urllib.parse import urlparse

import httpx

# --- app/main.py: the client lives in app.state, created once at startup ------
#
#   @asynccontextmanager
#   async def lifespan(app: FastAPI):
#       ...  # init_profiling, tracemalloc, etc.
#       app.state.http_client = httpx.AsyncClient()
#       try:
#           yield
#       finally:
#           await app.state.http_client.aclose()
#
# Endpoints get the client through `request: Request` → `request.app.state.http_client`
# and pass it as the FIRST argument (one consistent signature across the course):
#
#   @app.post("/images/fetch", status_code=201)
#   async def fetch_image(body: FetchRequest, request: Request) -> dict:
#       ...
#       return await fetch.fetch_one(request.app.state.http_client, body.url)
#
#   @app.post("/images/fetch-batch", status_code=201)
#   async def fetch_images_batch(body: FetchBatchRequest, request: Request) -> dict:
#       ...
#       results = await fetch.fetch_batch(request.app.state.http_client, body.urls)
#
# (import: from fastapi import Request)

# --- app/fetch.py ---------------------------------------------------------
# Saving goes through config.UPLOAD_DIR and storage.save_bytes (as in the original).

# from . import config, storage   # <- in app/fetch.py (only a snippet to move over here)


async def fetch_one(client: httpx.AsyncClient, url: str) -> dict:
    """The fixed version: `client` is passed in from outside, NOT created here.

    There is no `async with httpx.AsyncClient()` — connections are reused (keep-alive)
    thanks to the pool in `client`, so subsequent requests to the same host do not
    pay for a new connection or for building the client (SSLContext, ~2.3 ms CPU).
    """
    resp = await client.get(url, timeout=10.0)
    resp.raise_for_status()
    data = resp.content

    image_id = uuid.uuid4().hex
    suffix = Path(urlparse(url).path).suffix or ".jpg"
    dest = config.UPLOAD_DIR / f"{image_id}{suffix}"
    storage.save_bytes(dest, data)
    return {"id": image_id, "url": url, "size": len(data)}


async def fetch_batch(client: httpx.AsyncClient, urls: list[str]) -> list[dict]:
    """The fixed version: URLs downloaded IN PARALLEL through asyncio.gather.

    Each download catches its own HTTP error and returns an entry {"url":..., "error":...},
    the same as the sequential version from app/fetch.py.
    """

    async def _one(url: str) -> dict:
        try:
            return await fetch_one(client, url)
        except httpx.HTTPError as exc:
            return {"url": url, "error": str(exc)}

    return list(await asyncio.gather(*(_one(url) for url in urls)))
