"""solutions/images_fragmenty.py — naprawa cache THUMBNAIL_CACHE bez limitu (ćwiczenie 08, W1).

To NIE jest plik do podmiany 1:1 — pokazuje fragment do ręcznego przeniesienia
do app/images.py: zamień globalny, nieograniczony `THUMBNAIL_CACHE: dict` na
ograniczony cache z evikcją LRU (`collections.OrderedDict`), i podmień
bezpośrednie odwołania do dicta w `get_thumbnail` na wywołania `_cache_get`/
`_cache_put` poniżej.

Idea naprawy: THUMBNAIL_CACHE samo w sobie nie jest błędem — problem to BRAK
GÓRNEJ GRANICY liczby wpisów. LRU (Least Recently Used) usuwa wpis, który był
użyty najdawniej temu, zakładając że "gorące" (często odpytywane) miniatury
zostają w cache, a rzadko używane wypadają. Limit ogranicza liczbę wpisów,
nie ich bajty ani RSS procesu.

Endpoint miniatur to zwykłe `def`, więc serwer uruchamia go w puli wątków:
blokada trzyma razem każdą pełną operację na cache (odczyt + przesunięcie,
wstawienie + przesunięcie + evikcja). Obraz jest dekodowany i kodowany poza
blokadą, więc dwa jednoczesne chybienia dla tego samego klucza mogą oba
wygenerować miniaturę.
"""

from __future__ import annotations

import threading
from collections import OrderedDict

MAX_THUMBNAIL_CACHE_ITEMS = 200

# Zamiennik `THUMBNAIL_CACHE: dict[tuple[str, int], bytes] = {}` z app/images.py.
THUMBNAIL_CACHE: "OrderedDict[tuple[str, int], bytes]" = OrderedDict()
_CACHE_LOCK = threading.Lock()


def _cache_get(key: tuple[str, int]) -> bytes | None:
    """Zwraca wpis z cache i oznacza go jako ostatnio użyty (przesuwa na koniec)."""
    with _CACHE_LOCK:
        data = THUMBNAIL_CACHE.get(key)
        if data is not None:
            THUMBNAIL_CACHE.move_to_end(key)
        return data


def _cache_put(key: tuple[str, int], data: bytes) -> None:
    """Dodaje wpis do cache; jeśli przekroczono limit, usuwa najdawniej użyty."""
    with _CACHE_LOCK:
        THUMBNAIL_CACHE[key] = data
        THUMBNAIL_CACHE.move_to_end(key)
        if len(THUMBNAIL_CACHE) > MAX_THUMBNAIL_CACHE_ITEMS:
            THUMBNAIL_CACHE.popitem(last=False)


# W app/images.py, funkcja get_thumbnail:
#
#   def get_thumbnail(image_id: str, size: int) -> bytes:
#       cache_key = (image_id, size)
#       cached = _cache_get(cache_key)
#       if cached is not None:
#           return cached
#       ... (bez zmian: generowanie miniatury) ...
#       _cache_put(cache_key, data)
#       return data
