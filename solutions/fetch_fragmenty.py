"""solutions/fetch_fragmenty.py — naprawiona wersja pobierania obrazów (ćwiczenia 12-13, W3).

Dwie osobne naprawy, obie pokazane niżej:
  1. Współdzielony `httpx.AsyncClient` (żyje w `app.state`, nie tworzony per
     request) — przywraca keep-alive i pooling połączeń (ćwiczenie 12-13).
  2. `fetch_batch` pobiera URL-e RÓWNOLEGLE przez `asyncio.gather` zamiast
     sekwencyjnej pętli `for` (ćwiczenie 13).

To NIE jest plik do podmiany 1:1 (dotyka main.py + fetch.py naraz) — pokazuje
fragmenty do ręcznego przeniesienia.
"""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from urllib.parse import urlparse

import httpx

# --- app/main.py: klient żyje w app.state, tworzony raz przy starcie ------
#
#   @asynccontextmanager
#   async def lifespan(app: FastAPI):
#       ...  # init_profiling, tracemalloc itd.
#       app.state.http_client = httpx.AsyncClient()
#       try:
#           yield
#       finally:
#           await app.state.http_client.aclose()
#
# Endpointy dostają klienta przez `request: Request` → `request.app.state.http_client`
# i przekazują go jako PIERWSZY argument (jedna, spójna sygnatura w całym kursie):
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
# Zapis idzie przez config.UPLOAD_DIR i storage.save_bytes (jak w oryginale).

# from . import config, storage   # <- w app/fetch.py (tu tylko fragment do przeniesienia)


async def fetch_one(client: httpx.AsyncClient, url: str) -> dict:
    """Naprawiona wersja: `client` przekazany z zewnątrz, NIE tworzony tutaj.

    Brak `async with httpx.AsyncClient()` — połączenia są reużywane (keep-alive)
    dzięki poolowi w `client`, więc kolejne żądania do tego samego hosta nie
    płacą za nowe połączenie ani za budowę klienta (SSLContext, ~2,3 ms CPU).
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
    """Naprawiona wersja: URL-e pobierane RÓWNOLEGLE przez asyncio.gather.

    Każde pobranie łapie własny błąd HTTP i zwraca wpis {"url":..., "error":...},
    tak samo jak wersja sekwencyjna z app/fetch.py.
    """

    async def _one(url: str) -> dict:
        try:
            return await fetch_one(client, url)
        except httpx.HTTPError as exc:
            return {"url": url, "error": str(exc)}

    return list(await asyncio.gather(*(_one(url) for url in urls)))
