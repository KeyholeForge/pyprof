"""solutions/ex11_profiling.py — the cumulative version of app/profiling.py after exercise 11 (= the FINAL version).

Implemented EVERYTHING: init_profiling() with wall mode (ex. 11), tag_wrapper(),
tracemalloc. solutions/exFINAL_profiling.py has identical content.

Usage: cp solutions/ex11_profiling.py app/profiling.py
"""

from __future__ import annotations

import tracemalloc
from contextlib import contextmanager
from typing import Any, Iterator

import pyroscope

_STATE: dict[str, Any] = {
    "configured": False,
    "application_name": None,
    "server_address": None,
    "tags": None,
    "wall": False,
}


def is_configured() -> bool:
    """True if init_profiling() has already been called. Ready from the start."""
    return bool(_STATE["configured"])


def is_wall() -> bool:
    """True if the process started in wall-clock mode (PYROSCOPE_WALL=1)."""
    return bool(_STATE["wall"])


def status() -> dict[str, Any]:
    """The profiling state for GET /health. Ready from the start."""
    return {
        "configured": is_configured(),
        "wall": is_wall(),
        "mode": "wall" if is_wall() else "cpu",
        "tracemalloc": tracemalloc.is_tracing(),
    }


def init_profiling(
    app_name: str,
    server_address: str,
    tags: dict[str, str] | None = None,
    wall: bool = False,
) -> None:
    resolved_tags = {**(tags or {}), "mode": "wall" if wall else "cpu"}
    # Wall-clock mode = sample all threads, including those without the GIL (sleeping,
    # waiting on I/O, in fsync). Chosen ONCE, at process start:
    # calling pyroscope.configure() again while running changes nothing.
    pyroscope.configure(
        application_name=app_name,
        server_address=server_address,
        sample_rate=100,
        oncpu=not wall,
        gil_only=not wall,
        tags=resolved_tags,
    )
    _STATE.update(
        configured=True,
        application_name=app_name,
        server_address=server_address,
        tags=resolved_tags,
        wall=wall,
    )


@contextmanager
def tag_wrapper(tags: dict[str, str]) -> Iterator[None]:
    with pyroscope.tag_wrapper(tags):
        yield


def start_memory_tracking() -> None:
    """Starts tracemalloc (idempotent — does not reset the history)."""
    if not tracemalloc.is_tracing():
        tracemalloc.start()


def get_memory_snapshot(top_n: int = 10) -> list[dict[str, Any]]:
    """Top-N allocation lines: file, line, size_kb, count."""
    if not tracemalloc.is_tracing():
        # The first call only TURNS ON tracking — there is nothing to show yet.
        start_memory_tracking()
        return []
    snapshot = tracemalloc.take_snapshot()
    top_stats = snapshot.statistics("lineno")[:top_n]
    result = []
    for stat in top_stats:
        frame = stat.traceback[0]
        result.append(
            {
                "file": frame.filename,
                "line": frame.lineno,
                "size_kb": round(stat.size / 1024, 1),
                "count": stat.count,
            }
        )
    return result
