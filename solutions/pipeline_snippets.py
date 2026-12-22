"""solutions/pipeline_snippets.py — fixes for the F1b leak (exercise 09).

This is NOT a file to swap in 1:1 — snippets to move over by hand to
app/images.py (A, B) or app/pipeline.py (C). Imports as in app/images.py
(`BytesIO`, `threading`, `from . import pipeline`).

Cause: `apply_pipeline` builds a `FilterPipeline` on every request, and the
constructor does `EVENTS.subscribe(self.on_progress)`. A bound method holds
`self`, so the global list of subscribers keeps every graph alive.

Two fixes (A = the main one, B = the local one), C = variant B moved into the bus.
"""

from __future__ import annotations

import threading
from io import BytesIO

from app import pipeline  # in app/images.py: `from . import pipeline`
from app.images import _image_path

# --- A. The architectural fix (MAIN): the graph is built ONCE and shared ------
# Requests do not read state back from the pipeline (the image and the result are
# local in `run`; every request overwrites `last_output`, and `steps_seen` keeps
# counting across requests), so a single instance per preset serves all requests.
# It registers itself on the bus once — the number of subscribers is constant.

_PIPELINES: dict[str, "pipeline.FilterPipeline"] = {}
_PIPELINES_LOCK = threading.Lock()


def _get_pipeline(preset: str) -> "pipeline.FilterPipeline":
    pipe = _PIPELINES.get(preset)
    if pipe is None:
        with _PIPELINES_LOCK:  # `def` endpoints run in a thread pool
            pipe = _PIPELINES.get(preset)
            if pipe is None:
                pipe = _PIPELINES[preset] = pipeline.FilterPipeline(preset)
    return pipe


def apply_pipeline_shared(image_id: str, preset: str) -> tuple[bytes, int]:
    path = _image_path(image_id)
    pipe = _get_pipeline(preset)  # instead of pipeline.FilterPipeline(preset)
    img = pipeline.load_work_image(path)
    result = pipe.run(img)
    buf = BytesIO()
    result.save(buf, format="JPEG", quality=85)
    return buf.getvalue(), len(pipe.nodes)


# --- B. The local fix: unregistering in `finally` ---------------------------
# The graph is still created on every request (the build cost stays), but after
# the request it disappears from the bus, so the refcount drops to zero and the graph is
# freed (its memory goes back to the allocator, `00-theory.md`).


def apply_pipeline_finally(image_id: str, preset: str) -> tuple[bytes, int]:
    path = _image_path(image_id)
    pipe = pipeline.FilterPipeline(preset)
    try:
        img = pipeline.load_work_image(path)
        result = pipe.run(img)
        buf = BytesIO()
        result.save(buf, format="JPEG", quality=85)
        return buf.getvalue(), len(pipe.nodes)
    finally:
        pipe.close()  # EVENTS.unsubscribe(self.on_progress)


# --- C. Variant B in the bus: weak references (app/pipeline.py) ---------------
# The bus holds a `weakref.WeakMethod` instead of a bound method — when the last
# "regular" reference to the subscriber's `self` dies, the callback `_drop` removes
# the dead entry from the list. Note: this masks the missing unregistration and works
# only for bound methods (subscribing a lambda or a plain function raises TypeError).

import weakref  # noqa: E402


class WeakEventBus:
    def __init__(self) -> None:
        self._subscribers: list[weakref.WeakMethod] = []

    def subscribe(self, callback) -> None:
        self._subscribers.append(weakref.WeakMethod(callback, self._drop))

    def _drop(self, dead_ref) -> None:  # called when the subscriber's `self` has died
        try:
            self._subscribers.remove(dead_ref)
        except ValueError:
            pass

    def unsubscribe(self, callback) -> None:
        for ref in list(self._subscribers):
            if ref() == callback:
                self._subscribers.remove(ref)

    def publish(self, event: dict) -> None:
        for ref in list(self._subscribers):
            callback = ref()
            if callback is not None:
                callback(event)

    def __len__(self) -> int:
        return len(self._subscribers)


# --- How to see "who holds it" (a diagnosis step; the script from step 6 of exercise 09) ---
# Run it in a process where the leak has happened (step 6 first calls apply_pipeline
# 50 times in a fresh process). gc.get_referrers lists only the direct referrers among
# containers tracked by the GC; this walks one path for one object.
def describe(o) -> str:
    if type(o).__name__ == "method":
        return f"bound method {o.__func__.__qualname__}"
    if isinstance(o, dict):
        return f"module dict {o['__name__']}" if "__name__" in o else "dict"
    if isinstance(o, (list, tuple, set)):
        return f"{type(o).__name__} (len {len(o)})"
    return type(o).__name__


def who_holds_it(obj, max_depth: int = 6):
    """BFS over gc.get_referrers: from obj upwards, up to an application module dict."""
    import gc

    queue, visited = [[obj]], {id(obj)}
    while queue:
        chain = queue.pop(0)
        if len(chain) > max_depth:
            continue
        for ref in gc.get_referrers(chain[-1]):
            if type(ref).__name__ == "frame" or id(ref) in visited or ref is queue or ref is chain:
                continue
            visited.add(id(ref))
            if isinstance(ref, dict) and ref.get("__name__", "").startswith("app."):
                return chain + [ref]
            queue.append(chain + [ref])
    return None


def print_who_holds_it() -> None:
    import gc

    live = [o for o in gc.get_objects() if type(o) is pipeline.FilterPipeline]
    print("live FilterPipeline:", len(live), "| EVENTS subscribers:", len(pipeline.EVENTS))
    if live:
        chain = who_holds_it(live[0])
        print(" ← ".join(describe(x) for x in chain) if chain else "no path to an app module found")
