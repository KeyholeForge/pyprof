"""solutions/storage_fragmenty.py — naprawiony zapis na dysk (ćwiczenie 14, W4).

Fragment do ręcznego przeniesienia do app/storage.py: zamień `save_bytes`
na wersję niżej. Różnica: całe `data` trafia do pliku JEDNYM `f.write()` i jednym
`f.flush()`, a `os.fsync()` jest wywoływany raz na końcu — zamiast po każdym małym
kawałku. Ten `fsync` zostaw tylko wtedy, gdy plik musi przetrwać awarię systemu albo
zanik zasilania: dane przekazane już systemowi przeżywają śmierć procesu i bez niego.
"""

from __future__ import annotations

import os
from pathlib import Path


def save_bytes(path: Path, data: bytes, chunk_size: int = 8192) -> None:
    """Naprawiona wersja: bufor + jeden zapis + jeden fsync na końcu.

    `chunk_size` zostaje w sygnaturze dla zgodności API z app/storage.py
    (uczeń podmienia funkcję 1:1), ale nie jest już używany do dzielenia
    zapisu — cały `data` idzie w jednym `f.write()`. System plików i tak
    buforuje/dzieli zapis wewnętrznie w sposób znacznie wydajniejszy niż
    ręczne flush+fsync po każdym kawałku w Pythonie.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())  # jedno fsync na cały zapis, nie per-chunk


# W app/storage.py: podmień całe ciało `save_bytes` na powyższe (sygnatura
# zostaje identyczna, więc images.py/fetch.py nie wymagają zmian).
