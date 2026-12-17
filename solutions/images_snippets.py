"""solutions/images_snippets.py — the fix for the unbounded THUMBNAIL_CACHE (exercise 08, F1).

This is NOT a file to swap in 1:1 — it shows a snippet to move over by hand
to app/images.py: replace the global, unbounded `THUMBNAIL_CACHE: dict` with a
bounded cache with LRU eviction (`collections.OrderedDict`), and replace the
direct dict accesses in `get_thumbnail` with calls to `_cache_get`/
`_cache_put` below.

The idea of the fix: THUMBNAIL_CACHE itself is not a bug — the problem is the LACK OF
AN UPPER BOUND on its number of entries. LRU (Least Recently Used) removes the entry that was
used the longest time ago, assuming that "hot" (frequently requested) thumbnails
stay in the cache and rarely used ones drop out. The limit bounds the number of
entries, not their bytes or the process RSS.

The thumbnail endpoint is a plain `def`, so the server runs it in a thread pool:
the lock keeps each complete cache operation (lookup + move, insert + move +
eviction) together. The image is decoded and encoded outside the lock, so two
simultaneous misses for the same key can both generate the thumbnail.
"""

from __future__ import annotations

import threading
from collections import OrderedDict

MAX_THUMBNAIL_CACHE_ITEMS = 200

# A replacement for `THUMBNAIL_CACHE: dict[tuple[str, int], bytes] = {}` from app/images.py.
THUMBNAIL_CACHE: "OrderedDict[tuple[str, int], bytes]" = OrderedDict()
_CACHE_LOCK = threading.Lock()


def _cache_get(key: tuple[str, int]) -> bytes | None:
    """Returns the cache entry and marks it as most recently used (moves it to the end)."""
    with _CACHE_LOCK:
        data = THUMBNAIL_CACHE.get(key)
        if data is not None:
            THUMBNAIL_CACHE.move_to_end(key)
        return data


def _cache_put(key: tuple[str, int], data: bytes) -> None:
    """Adds an entry to the cache; if the limit is exceeded, removes the least recently used one."""
    with _CACHE_LOCK:
        THUMBNAIL_CACHE[key] = data
        THUMBNAIL_CACHE.move_to_end(key)
        if len(THUMBNAIL_CACHE) > MAX_THUMBNAIL_CACHE_ITEMS:
            THUMBNAIL_CACHE.popitem(last=False)


# In app/images.py, the get_thumbnail function:
#
#   def get_thumbnail(image_id: str, size: int) -> bytes:
#       cache_key = (image_id, size)
#       cached = _cache_get(cache_key)
#       if cached is not None:
#           return cached
#       ... (unchanged: thumbnail generation) ...
#       _cache_put(cache_key, data)
#       return data
