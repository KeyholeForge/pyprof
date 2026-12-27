"""solutions/storage_snippets.py — the fixed disk write (exercise 14, F4).

A snippet to move over by hand to app/storage.py: replace `save_bytes`
with the version below. The difference: all of `data` goes to the file with ONE
`f.write()` and one `f.flush()`, and `os.fsync()` is called once at the end — instead
of after every small chunk. Keep that `fsync` only if the file must survive a system
crash or a power loss: data already handed to the OS survives the death of the process
without it.
"""

from __future__ import annotations

import os
from pathlib import Path


def save_bytes(path: Path, data: bytes, chunk_size: int = 8192) -> None:
    """The fixed version: a buffer + one write + one fsync at the end.

    `chunk_size` stays in the signature for API compatibility with app/storage.py
    (the learner swaps the function 1:1), but it is no longer used to split
    the write — all of `data` goes in a single `f.write()`. The file system
    buffers/splits the write internally anyway, far more efficiently than
    a manual flush+fsync after every chunk in Python.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())  # one fsync for the whole write, not per chunk


# In app/storage.py: replace the whole body of `save_bytes` with the above (the signature
# stays identical, so images.py/fetch.py need no changes).
