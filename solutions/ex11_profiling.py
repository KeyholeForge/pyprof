"""solutions/ex11_profiling.py — kumulatywna wersja app/profiling.py po ćwiczeniu 11 (= wersja FINALNA).

Zaimplementowane WSZYSTKO: init_profiling() z trybem wall (ćw. 11), tag_wrapper(),
tracemalloc. solutions/exFINAL_profiling.py ma identyczną zawartość.

Użycie: cp solutions/ex11_profiling.py app/profiling.py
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
    """True, jeśli init_profiling() zostało już wywołane. Gotowe od startu."""
    return bool(_STATE["configured"])


def is_wall() -> bool:
    """True, jeśli proces wystartował w trybie wall-clock (PYROSCOPE_WALL=1)."""
    return bool(_STATE["wall"])


def status() -> dict[str, Any]:
    """Stan profilowania dla GET /health. Gotowe od startu."""
    return {
        "configured": is_configured(),
        "wall": is_wall(),
        "tryb": "wall" if is_wall() else "cpu",
        "tracemalloc": tracemalloc.is_tracing(),
    }


def init_profiling(
    app_name: str,
    server_address: str,
    tags: dict[str, str] | None = None,
    wall: bool = False,
) -> None:
    resolved_tags = {**(tags or {}), "tryb": "wall" if wall else "cpu"}
    # Tryb wall-clock = próbkuj wszystkie wątki, także te bez GIL-a (śpiące,
    # czekające na I/O, w fsync). Wybierany RAZ, przy starcie procesu:
    # ponowne pyroscope.configure() w trakcie działania nic nie zmienia.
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
    """Uruchamia tracemalloc (idempotentnie — nie resetuje historii)."""
    if not tracemalloc.is_tracing():
        tracemalloc.start()


def get_memory_snapshot(top_n: int = 10) -> list[dict[str, Any]]:
    """Top-N linii alokacji: file, line, size_kb, count."""
    if not tracemalloc.is_tracing():
        # Pierwsze wywołanie tylko WŁĄCZA śledzenie — nie ma jeszcze czego pokazać.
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
