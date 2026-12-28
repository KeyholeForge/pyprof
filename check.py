#!/usr/bin/env python3
"""check.py — machine verification of the "definition of done" criteria for the pyprof course.

Usage:
    python check.py ex01        # checks the criteria of exercise 1
    python check.py --all       # checks all the implemented exercises

Two kinds of assertions:
  - FILE-BASED / static (grep over app/*.py, existence of files in profiles/) —
    they always work and need neither a running application nor Docker.
  - NETWORK (HTTP to the application :8040 and/or Pyroscope :4040) — if the service
    does not respond within 2s, the result is SKIP (not FAIL) — a missing infrastructure
    is not the same thing as an exercise you have not passed.

Criteria that cannot be checked by a machine (e.g. "you understand why") stay only
in the exercise text, not here.
"""

from __future__ import annotations

import json
import pstats
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
APP_DIR = REPO_ROOT / "app"
PROFILES_DIR = REPO_ROOT / "profiles"

APP_BASE_URL = "http://127.0.0.1:8040"
PYROSCOPE_BASE_URL = "http://127.0.0.1:4040"
HTTP_TIMEOUT = 2.0


class Skip(Exception):
    """Raised when an assertion needs unavailable infrastructure (not a FAIL)."""


class Fail(Exception):
    """Raised when an assertion ran, but the criterion is not met."""


# --- helpers -----------------------------------------------------------------


def _read(path: Path) -> str:
    if not path.exists():
        raise Fail(f"Missing file: {path.relative_to(REPO_ROOT)}")
    return path.read_text(encoding="utf-8")


def _read_artifact(name: str) -> str:
    """The content of an artifact from profiles/ — it must exist, not be empty and not be a template."""
    path = PROFILES_DIR / name
    _file_nonempty(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if "PLACEHOLDER" in text:
        raise Fail(f"profiles/{name} contains PLACEHOLDER — save your own result.")
    return text


def _file_nonempty(path: Path) -> None:
    if not path.exists():
        raise Fail(
            f"Missing file {path.relative_to(REPO_ROOT)} — generate it following "
            f"the steps of the exercise."
        )
    if path.stat().st_size == 0:
        raise Fail(f"File {path.relative_to(REPO_ROOT)} is empty.")


def _http_json(method: str, url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            status = resp.status
            payload = resp.read()
    except urllib.error.HTTPError as exc:
        status = exc.code
        payload = exc.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise Skip(f"Unavailable: {url} ({exc})")
    try:
        parsed = json.loads(payload) if payload else {}
    except json.JSONDecodeError:
        parsed = {}
    return {"status": status, "body": parsed}


def _health() -> dict:
    """GET /health — 200 and JSON with the application state (pid, started_at, profiling)."""
    resp = _http_json("GET", f"{APP_BASE_URL}/health")
    if resp["status"] != 200:
        raise Fail(f"GET /health → HTTP {resp['status']}, expected 200")
    return resp["body"]


def _pyroscope_samples(selector: str, since: float) -> int:
    """The total value of the profile (`numTicks`) in Pyroscope since `since` (epoch, seconds).

    We ask about the window SINCE THE APPLICATION STARTED (at most the last hour),
    not about "the last hour" in general — Pyroscope remembers data from earlier
    runs (including from the solutions), and those must not count. The query
    filters by time window and labels, not by process or profiler mode: samples
    of another process of the same service sent in that window would count too.
    The value is in profile units (ns of aggregated sample weight), not a sample
    count; 0 = no data.
    """
    now = time.time()
    query = f"process_cpu:cpu:nanoseconds:cpu:nanoseconds{{{selector}}}"
    params = urllib.parse.urlencode(
        {
            "query": query,
            "from": int(max(since, now - 3600) * 1000),
            "until": int(now * 1000),
            "format": "json",
        }
    )
    url = f"{PYROSCOPE_BASE_URL}/pyroscope/render?{params}"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            body = json.loads(resp.read())
    except urllib.error.HTTPError as exc:  # before URLError: HTTPError is its subclass
        raise Fail(f"Pyroscope render → HTTP {exc.code}")
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise Skip(f"Unavailable: {url} ({exc})")
    return int(body.get("flamebearer", {}).get("numTicks", 0))


# --- assertions per exercise -----------------------------------------------


def check_ex01() -> str:
    """Ex. 01: init_profiling — the application sends samples to Pyroscope."""
    health = _health()
    if not health.get("profiling", {}).get("configured"):
        raise Fail(
            "GET /health: profiling.configured = false — init_profiling() "
            "did not work (a TODO skeleton?). Implement it in "
            "app/profiling.py and restart the application."
        )
    ticks = _pyroscope_samples('service_name="pixelforge"', health["started_at"])
    if ticks == 0:
        raise Fail(
            "Pyroscope has no service_name='pixelforge' samples in the window since "
            "the application started (at most the last hour). Generate traffic "
            "(python loadgen.py --duration 20 --concurrency 3) and wait about "
            "15-20 s for the samples to arrive."
        )
    return (
        "/health: profiling.configured; Pyroscope has pixelforge samples in the window "
        "since the application started (at most the last hour) "
        f"({ticks / 1e9:.2f} s of aggregated sample weight)"
    )


def check_ex02() -> str:
    """Ex. 02: py-spy top/dump on a live process — a saved snapshot."""
    text = _read_artifact("ex02_dump.txt")
    if "Thread" not in text or "app/" not in text:
        raise Fail(
            "profiles/ex02_dump.txt does not look like the output of `py-spy dump --locals` "
            "from the pixelforge application (missing the word 'Thread' and/or the paths 'app/'). "
            "Take the dump while loadgen is still sending traffic — after it ends the "
            "threads wait outside app/ code."
        )
    return (
        "profiles/ex02_dump.txt: looks like a dump of thread stacks with app/ frames "
        "(content heuristic — compare 'Process <pid>' with /health yourself)"
    )


def check_ex03() -> str:
    """Ex. 03: cProfile + snakeviz — a saved .prof profile."""
    path = PROFILES_DIR / "ex03_sepia.prof"
    _file_nonempty(path)
    try:
        stats = pstats.Stats(str(path))
    except Exception as exc:  # noqa: BLE001
        raise Fail(f"profiles/ex03_sepia.prof is not a valid cProfile file: {exc!r}")
    if not any(func[2] == "_sepia_naive" for func in stats.stats):
        raise Fail("profiles/ex03_sepia.prof has no _sepia_naive function — you are profiling the wrong path.")
    return "profiles/ex03_sepia.prof: a valid cProfile, _sepia_naive is visible"


def check_ex04() -> str:
    """Ex. 04: tag_wrapper — per-endpoint tags visible in Pyroscope."""
    health = _health()
    ticks = _pyroscope_samples('service_name="pixelforge",endpoint=~".+"', health["started_at"])
    if ticks == 0:
        raise Fail(
            "Pyroscope has no pixelforge samples with the 'endpoint' tag in the window "
            "since the application started (at most the last hour) — check "
            "tag_wrapper() in app/profiling.py and generate traffic "
            "(python loadgen.py --duration 15) AFTER restarting the application."
        )
    return (
        "Pyroscope has pixelforge samples with the 'endpoint' tag in the window since "
        "the application started (at most the last hour) "
        f"({ticks / 1e9:.2f} s of aggregated sample weight)"
    )


def _sepia_fixed() -> bool:
    """Whether app/images.py computes sepia with Pillow (exercises 05 and 15), read from the code.

    True when `apply_filter` (directly or in a helper called there) contains the call
    `.convert(..., matrix=SEPIA_MATRIX)` and nothing in the module calls `_sepia_naive`.
    Comments and docstrings do not count; the function itself may stay defined.
    """
    import ast

    tree = ast.parse(_read(APP_DIR / "images.py"))
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def called(call):
        return getattr(call.func, "id", getattr(call.func, "attr", None))

    def calls_in(node):
        return [n for n in ast.walk(node) if isinstance(n, ast.Call)]

    def pillow_sepia(call):
        return called(call) == "convert" and any(
            k.arg == "matrix" and getattr(k.value, "id", None) == "SEPIA_MATRIX" for k in call.keywords
        )

    naive = [c for c in calls_in(tree) if called(c) == "_sepia_naive"]
    in_apply = calls_in(funcs["apply_filter"]) if "apply_filter" in funcs else []
    helpers = {called(c) for c in in_apply if called(c) in funcs and called(c) != "apply_filter"}
    pillow = any(pillow_sepia(c) for c in in_apply) or any(
        pillow_sepia(c) for h in helpers for c in calls_in(funcs[h])
    )
    return pillow and not naive


def check_ex05() -> str:
    """Ex. 05: fixing the naive sepia — Image.convert(matrix=...) instead of a loop."""
    if not _sepia_fixed():
        raise Fail(
            "app/images.py still computes sepia with a naive Python loop — replace "
            "the call _sepia_naive(img) with img.convert(\"RGB\", "
            "matrix=SEPIA_MATRIX) (see solutions/filters_snippets.py)."
        )
    return "app/images.py: the sepia filter computed by Image.convert(matrix=...)"


def check_ex06() -> str:
    """Ex. 06: timeit microbenchmarks — saved results."""
    text = _read_artifact("ex06_timeit.txt")
    if len(re.findall(r"loops?, best of", text)) < 2:
        raise Fail("profiles/ex06_timeit.txt: expected two `python -m timeit` results (naive and Pillow).")
    return "profiles/ex06_timeit.txt: two timeit results (naive vs Pillow)"


def check_ex07() -> str:
    """Ex. 07: tracemalloc via /debug/memory (two calls, the second must have data)."""
    first = _http_json("GET", f"{APP_BASE_URL}/debug/memory")
    if first["status"] == 501:
        raise Fail("GET /debug/memory → 501: profiling.py is not implemented yet")
    if first["status"] != 200:
        raise Fail(f"GET /debug/memory → HTTP {first['status']}, expected 200")
    resp = _http_json("GET", f"{APP_BASE_URL}/debug/memory")
    if resp["status"] != 200:
        raise Fail(f"Second GET /debug/memory → HTTP {resp['status']}, expected 200")
    top = resp["body"].get("top_allocations", [])
    if not top:
        raise Fail(
            "The second GET /debug/memory returned an empty top_allocations list — "
            "get_memory_snapshot() should start tracking on the first call "
            "(start_memory_tracking()) and take a snapshot once tracking is on."
        )
    if not {"file", "line", "size_kb", "count"} <= set(top[0]):
        raise Fail(f"A top_allocations entry has the wrong fields: {top[0]}")
    return f"GET /debug/memory → 200, {len(top)} top_allocations entries"


def _thumbnail_cache_limit(images) -> int:
    """The declared capacity of the variant in use.

    With functools.lru_cache on get_thumbnail: the decorator's maxsize
    (MAX_THUMBNAIL_CACHE_ITEMS is then ignored). With the manual dictionary:
    MAX_THUMBNAIL_CACHE_ITEMS.
    """
    info = getattr(images.get_thumbnail, "cache_info", None)
    if callable(info):
        limit, source = info().maxsize, "functools.lru_cache maxsize"
    else:
        limit, source = getattr(images, "MAX_THUMBNAIL_CACHE_ITEMS", None), "MAX_THUMBNAIL_CACHE_ITEMS"
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise Fail(
            f"app/images.py declares no positive cache limit ({source} is {limit!r}) — define "
            "MAX_THUMBNAIL_CACHE_ITEMS (step 7) or use functools.lru_cache(maxsize=N)."
        )
    return limit


def _thumbnail_cache_entries(images) -> int:
    """The number of entries of the variant in use.

    With functools.lru_cache: cache_info().currsize, and THUMBNAIL_CACHE must stay
    empty — a dictionary still filled next to the decorator is a second cache
    (review answer 3). With the manual dictionary: len(THUMBNAIL_CACHE).
    """
    cache = getattr(images, "THUMBNAIL_CACHE", None)
    info = getattr(images.get_thumbnail, "cache_info", None)
    if callable(info):
        if cache is not None and len(cache) > 0:
            raise Fail(
                f"get_thumbnail uses functools.lru_cache, but THUMBNAIL_CACHE still received {len(cache)} "
                f"{'entry' if len(cache) == 1 else 'entries'} — with the decorator, remove the dictionary from the function body (review answer 3)."
            )
        return info().currsize
    if cache is None:
        raise Fail("app/images.py: neither THUMBNAIL_CACHE nor get_thumbnail.cache_info() — cannot count entries.")
    return len(cache)


def _bounded_thumbnail_cache() -> str:
    """Fills the thumbnail cache INSIDE the check.py process and counts its entries (F1).

    The test is behavioral (it calls get_thumbnail with more distinct keys than the
    limit), so it cannot be fooled by names in a comment. It tests the two documented
    variants separately: for functools.lru_cache it reads the decorator's capacity
    and entry count and checks that THUMBNAIL_CACHE is not still populated; for the
    manual dictionary it reads MAX_THUMBNAIL_CACHE_ITEMS and len(THUMBNAIL_CACHE)
    and checks which key is replaced once the cache is full. The test images live
    in a private temporary directory, so application uploads are not touched.
    """
    import importlib
    import tempfile

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    try:
        images = importlib.import_module("app.images")
        from PIL import Image
    except Exception as exc:  # noqa: BLE001
        raise Fail(f"Cannot import app.images: {exc!r}")
    config = importlib.import_module("app.config")
    limit = _thumbnail_cache_limit(images)
    sizes = range(32, 385)  # the sizes loadgen draws from
    target = max(1000, limit + 200)
    n_images = -(-target // len(sizes))
    if n_images > 30:
        raise Fail(f"The cache limit ({limit}) is too large for this check (at most ~10000 entries).")
    ids = [f"ex08check{i}" for i in range(n_images)]
    keys = [(image_id, size) for image_id in ids for size in sizes]
    upload_dir = config.UPLOAD_DIR
    with tempfile.TemporaryDirectory(prefix="ex08check-") as tmp:
        config.UPLOAD_DIR = Path(tmp)
        try:
            for i, image_id in enumerate(ids):
                Image.new("RGB", (64, 48), (40 + i, 120, 200)).save(Path(tmp) / f"{image_id}.jpg", format="JPEG")
            clear = getattr(images.get_thumbnail, "cache_clear", None)
            if callable(clear):
                clear()
            cache = getattr(images, "THUMBNAIL_CACHE", None)
            if cache is not None:
                cache.clear()
            try:
                first = images.get_thumbnail(*keys[0])
                for key in keys[1:]:
                    images.get_thumbnail(*key)
                again = images.get_thumbnail(*keys[0])
            except Exception as exc:  # noqa: BLE001
                raise Fail(f"images.get_thumbnail raised an exception: {exc!r}")
            if again != first:
                raise Fail("get_thumbnail returned different bytes for the same (image_id, size).")
            entries = _thumbnail_cache_entries(images)
            if entries > limit:
                raise Fail(
                    f"After {len(keys)} distinct (image_id, size) keys the cache holds {entries} entries, "
                    f"more than its limit {limit} — no eviction observed (see solutions/images_snippets.py)."
                )
            if entries < limit:
                raise Fail(
                    f"After {len(keys)} distinct (image_id, size) keys the cache holds {entries} entries, "
                    f"fewer than its limit {limit} — it should fill up to the limit and then evict."
                )
            order = ""
            manual = not callable(getattr(images.get_thumbnail, "cache_info", None))
            if manual and isinstance(cache, dict) and limit == 1:
                # Limit 1: a new key must replace the old one, not be dropped itself.
                cache.clear()
                images.get_thumbnail(*keys[0])
                images.get_thumbnail(*keys[1])
                if keys[1] not in cache or keys[0] in cache or len(cache) != 1:
                    raise Fail(
                        "The eviction keeps the old entry: with limit 1 a new key should replace "
                        "the previous one (popitem(last=False) removes the least recently used)."
                    )
                order = ", replacement checked"
            elif manual and isinstance(cache, dict):
                # LRU: fill to the limit, hit the oldest entry, add a new key: the second oldest goes.
                cache.clear()
                for key in keys[:limit]:
                    images.get_thumbnail(*key)
                images.get_thumbnail(*keys[0])
                images.get_thumbnail(*keys[limit])
                if keys[limit] not in cache or keys[0] not in cache or keys[1] in cache or len(cache) != limit:
                    raise Fail(
                        "The eviction is not LRU: after a hit on the oldest entry, the next new key "
                        "should evict the second oldest, not the one just used (move_to_end on a hit)."
                    )
                order = ", LRU order checked"
            noun = "entry" if entries == 1 else "entries"
            return f"{len(keys)} distinct keys → {entries} {noun} (limit {limit}){order}"
        finally:
            config.UPLOAD_DIR = upload_dir


def _read_memray_leaks_report(name: str) -> str:
    """Looks for the markers of a memray --leaks report: the report title and the path app/images.py.

    It does not verify the allocation stacks — that is a check in the browser.
    """
    path = PROFILES_DIR / name
    _file_nonempty(path)
    html = path.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"<title>memray - [^<]*report \(memory leaks\)</title>", html):
        raise Fail(
            f"profiles/{name} is not a memray report generated with --leaks — "
            "save `memray flamegraph --leaks` from thumbnail traffic (the state BEFORE the fix)."
        )
    if not re.search(r"app[/\\]+images\.py", html):
        raise Fail(f"profiles/{name}: the memray report does not mention app/images.py.")
    return html


def check_ex08() -> str:
    """Ex. 08: fixing the unbounded THUMBNAIL_CACHE (F1) + memray --leaks.

    The report check only matches markers (the --leaks report title and the path
    app/images.py); it does not verify the allocation stacks, nor when or under
    what traffic the report was recorded.
    """
    _read_memray_leaks_report("ex08_leak.html")
    result = _bounded_thumbnail_cache()
    return f"profiles/ex08_leak.html: matched memray --leaks report markers; thumbnail cache bounded: {result}"


def _live_pipeline_growth(requests: int = 30) -> dict:
    """Runs pipeline requests (F1b) INSIDE the check.py process and counts what stays alive.

    For every preset: `requests` identical requests on a test image, then `requests`
    requests on a damaged test image (each of them raises inside apply_pipeline, after
    the graph was built). The test images live in a private temporary directory, so
    application uploads are not touched. Returns the live FilterPipeline objects and
    the growth of the EVENTS bus after all of them.

    The test is behavioral (it counts live objects through gc), so it cannot be
    fooled by a comment or docstring in the code, and it does not need a running application.
    """
    import gc
    import importlib
    import tempfile

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    try:
        images = importlib.import_module("app.images")
        pipeline = importlib.import_module("app.pipeline")
        from PIL import Image
    except Exception as exc:  # noqa: BLE001
        raise Fail(f"Cannot import app.images / app.pipeline: {exc!r}")
    config = importlib.import_module("app.config")
    presets = list(pipeline.PRESETS)
    upload_dir = config.UPLOAD_DIR
    with tempfile.TemporaryDirectory(prefix="ex09check-") as tmp:
        config.UPLOAD_DIR = Path(tmp)
        try:
            Image.new("RGB", (200, 150), (90, 120, 200)).save(Path(tmp) / "ex09check.jpg", format="JPEG")
            (Path(tmp) / "ex09broken.jpg").write_bytes(b"not a JPEG")
            before = len(pipeline.EVENTS)
            for preset in presets:
                for _ in range(requests):
                    try:
                        images.apply_pipeline("ex09check", preset)
                    except Exception as exc:  # noqa: BLE001
                        raise Fail(f"images.apply_pipeline('ex09check', {preset!r}) raised an exception: {exc!r}")
                for _ in range(requests):
                    try:
                        images.apply_pipeline("ex09broken", preset)
                    except Exception:  # noqa: BLE001 — expected: the image cannot be decoded
                        pass
                    else:
                        raise Fail("images.apply_pipeline accepted a damaged image — the error path was not tested.")
            gc.collect()
            live = sum(1 for o in gc.get_objects() if type(o) is pipeline.FilterPipeline)
            return {
                "presets": presets,
                "requests": requests,
                "live": live,
                "subscribers": len(pipeline.EVENTS) - before,
                "bus": type(pipeline.EVENTS).__name__,
            }
        finally:
            config.UPLOAD_DIR = upload_dir


def _read_memray_pipeline_leaks_report(name: str) -> str:
    """Looks for the markers of a memray --leaks report: the report title and `apply_pipeline`.

    Also accepts a report made with --no-web. It does not verify the allocation stacks,
    nor when the report was recorded (a report made after the fix has the same markers) —
    that is a check in the browser.
    """
    path = PROFILES_DIR / name
    _file_nonempty(path)
    html = path.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"<title>memray - [^<]*report \(memory leaks\)</title>", html):
        raise Fail(
            f"profiles/{name} is not a memray report generated with --leaks — "
            "save `memray flamegraph --leaks` from /pipeline traffic (the state BEFORE the fix)."
        )
    if "apply_pipeline" not in html:
        raise Fail(
            f"profiles/{name}: the memray report does not mention apply_pipeline — "
            "record it under /pipeline traffic (step 5)."
        )
    return html


def _report_concatenates(src: str) -> bool:
    """True if `generate_batch_report` in app/reports.py uses `x += …` (★ Bonus B left in place).

    It reads the code, not the docstrings and comments (they mention `report +=` on purpose).
    """
    import ast

    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        raise Fail(f"app/reports.py does not parse: {exc}")
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "generate_batch_report":
            return any(isinstance(n, ast.AugAssign) and isinstance(n.op, ast.Add) for n in ast.walk(node))
    raise Fail("app/reports.py: no function generate_batch_report.")


def check_ex09() -> str:
    """Ex. 09: fixing the F1b leak (a graph per request registered in EVENTS) + diagnosis notes.

    The behavioral check accepts fix A (a shared graph per preset) and fix B (unsubscribe
    in finally). The report check only matches markers; it cannot tell a report recorded
    before the fix from one recorded after it.
    """
    result = _live_pipeline_growth(30)
    presets, requests, live, subscribers = result["presets"], result["requests"], result["live"], result["subscribers"]
    limit = len(presets)
    # A constant, not a function of the number of requests: a shared graph = 1 per preset, unsubscribe in finally = 0.
    if live > limit or subscribers > limit:
        raise Fail(
            f"After {requests} identical requests per preset ({', '.join(presets)}) and {requests} failing ones, "
            f"{live} FilterPipeline objects are alive and the EVENTS bus grew by {subscribers} subscribers "
            f"(allowed: at most {limit}, one per preset) — the graph is still leaking, also on the error path? "
            f"Fix it in app/images.py (see solutions/pipeline_snippets.py)."
        )
    if result["bus"] != "EventBus":
        raise Fail(
            f"app/pipeline.py: EVENTS is a {result['bus']}, not the original EventBus — "
            "restore it after ★ Bonus A (a weak bus masks the leak instead of fixing it)."
        )
    _read_memray_pipeline_leaks_report("ex09_leak.html")
    src = _read(APP_DIR / "reports.py")
    if _report_concatenates(src):
        raise Fail("app/reports.py has `+=` concatenation in a loop in generate_batch_report — restore the list + join (★ F7).")
    notes = _read_artifact("ex09_notes.md")
    missing = [w for w in ("get_referrers", "EVENTS") if w not in notes]
    if len(notes) < 200 or missing:
        raise Fail(
            "profiles/ex09_notes.md: write down the numbers (RSS/instance count before and after), the reference chain from "
            "gc.get_referrers to EVENTS and the justification of the fix you chose (min. 200 characters; the words "
            f"`get_referrers` and `EVENTS`){'; missing: ' + ', '.join(missing) if missing else ''}."
        )
    fix = "shared graph (A)" if live == limit else "unsubscribe (B)" if live == 0 else "bounded"
    noun = "object" if live == 1 else "objects"
    return (
        f"after {requests} identical + {requests} failing requests per preset: {live} live FilterPipeline {noun}, "
        f"bus +{subscribers} ({fix}); ex09_leak.html matched memray --leaks report markers; ex09_notes.md saved"
    )


def check_ex10() -> str:
    """Ex. 10: the GIL — comparing threads vs processes (gil_demo.py)."""
    text = _read_artifact("ex10_gil_notes.txt")
    lines = text.lower().splitlines()
    missing = [
        mode for mode in ("sequential", "threads", "processes")
        if not any(mode in line and re.search(r"\d+[.,]\d+", line) for line in lines)
    ]
    if missing:
        raise Fail(
            "profiles/ex10_gil_notes.txt: expected one line per mode (sequential, "
            "threads, processes) with its time with a decimal part, e.g. "
            f"'sequential: <Time> s'. Missing: {', '.join(missing)}."
        )
    numbers = re.findall(r"\d+[.,]\d+", text)
    return f"profiles/ex10_gil_notes.txt: {len(numbers)} numbers, a decimal number on a line for each of the three modes"


def check_ex11() -> str:
    """Ex. 11: wall-clock mode chosen at startup — samples with the mode=wall tag."""
    health = _health()
    prof = health.get("profiling", {})
    if not prof.get("configured"):
        raise Fail("GET /health: profiling.configured = false — do exercise 01 first.")
    if not prof.get("wall"):
        raise Fail(
            "The application runs in CPU mode (profiling.wall = false). Start it "
            "again with PYROSCOPE_WALL=1 (the mode is chosen at process start) "
            "and make sure init_profiling() handles the `wall` parameter."
        )
    ticks = _pyroscope_samples('service_name="pixelforge",mode="wall"', health["started_at"])
    if ticks == 0:
        raise Fail(
            "No samples with the mode=wall tag since the process start — init_profiling() "
            "should add the mode=wall tag and oncpu=False, gil_only=False. "
            "Generate traffic and wait about 15-20 s."
        )
    return f"/health: wall mode; Pyroscope has mode=wall samples since the process start ({ticks / 1e9:.1f} s of aggregated sample weight)"


def check_ex12() -> str:
    """Ex. 12: fixing F3a — a shared httpx.AsyncClient."""
    fetch_src = _read(APP_DIR / "fetch.py")
    main_src = _read(APP_DIR / "main.py")
    if "async with httpx.AsyncClient() as client:" in fetch_src:
        raise Fail(
            "app/fetch.py still creates a new httpx.AsyncClient() per call "
            "— move the client to app.state (see solutions/fetch_snippets.py)."
        )
    if "http_client" not in main_src:
        raise Fail(
            "app/main.py: I can see no shared client in app.state "
            "(expected e.g. app.state.http_client in lifespan)."
        )
    return "No per-request httpx.AsyncClient(); a shared client in app.state"


def check_ex13() -> str:
    """Ex. 13: fixing F3b — fetch_batch in parallel through asyncio.gather."""
    src = _read(APP_DIR / "fetch.py")
    # Note: it is NOT enough to search for the substring "asyncio.gather" — it also appears
    # in the docstring as a description of the fix (a false PASS on unchanged code).
    # We look for a REAL call (await ... asyncio.gather().
    if not re.search(r"await\s+asyncio\.gather\(", src):
        raise Fail(
            "app/fetch.py: fetch_batch still downloads the URLs sequentially in a "
            "for loop — replace it with `await asyncio.gather(...)` (see "
            "solutions/fetch_snippets.py)."
        )
    return "app/fetch.py: fetch_batch uses asyncio.gather"


def check_ex14() -> str:
    """Ex. 14: fixing F4 — a buffer + one write/fsync instead of fsync per chunk.

    A behaviour test, not a text search: save_bytes writes a 2 MiB test file into a
    temporary directory and we count the os.fsync calls (F4 makes one per 8 KiB chunk,
    the fix at most one; no fsync at all is also accepted, see the save_bytes docstring).
    """
    import importlib
    import os
    import tempfile

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    try:
        storage = importlib.import_module("app.storage")
    except Exception as exc:  # noqa: BLE001
        raise Fail(f"Cannot import app.storage: {exc!r}")
    data = os.urandom(2 * 1024 * 1024)  # larger than any corpus file (≤ 1.5 MB)
    calls = 0
    real_fsync = os.fsync

    def counting_fsync(fd: int) -> None:
        nonlocal calls
        calls += 1
        real_fsync(fd)

    # every name under which app.storage holds os.fsync (also `from os import fsync as ...`)
    aliases = [name for name, value in vars(storage).items() if value is real_fsync]
    with tempfile.TemporaryDirectory(prefix="ex14check-") as tmp:
        path = Path(tmp) / "ex14check.bin"
        os.fsync = counting_fsync
        for name in aliases:
            setattr(storage, name, counting_fsync)
        try:
            storage.save_bytes(path, data)
        except Exception as exc:  # noqa: BLE001
            raise Fail(f"app/storage.py: save_bytes raised an exception: {exc!r}")
        finally:
            os.fsync = real_fsync
            for name in aliases:
                setattr(storage, name, real_fsync)
        written = path.read_bytes() if path.exists() else b""
    if len(written) != len(data):
        raise Fail(
            f"app/storage.py: save_bytes wrote {len(written)} B instead of the {len(data)} B "
            "it was given — the file must contain exactly the data."
        )
    if written != data:
        raise Fail(
            "app/storage.py: save_bytes wrote the right number of bytes, but not the data "
            "it was given — the file must contain exactly the data."
        )
    if calls > 1:
        raise Fail(
            f"app/storage.py: save_bytes called fsync {calls} times for one 2 MiB file "
            "— write the whole data with a single f.write(data) and call fsync at most once, "
            "at the end (see solutions/storage_snippets.py)."
        )
    return f"app/storage.py: save_bytes writes the data correctly with at most one fsync per file ({calls} for a 2 MiB file)"


def check_ex15() -> str:
    """Ex. 15: comparing profiles over time (the version tag).

    A static check of the sepia fix: in `apply_filter` (directly or in a helper
    called there) the call pattern `.convert(..., matrix=SEPIA_MATRIX)`, and no call
    of `_sepia_naive` anywhere in the module (calls, not comments or docstrings). It
    does not run the filter. Then the notes: the compared pair on the lines
    `Before version: …` and `After version: …`, and cpu samples of exactly that pair
    in Pyroscope from the last hour. It does not check whether the conclusions in the
    notes are right.
    """
    if not _sepia_fixed():
        raise Fail(
            "app/images.py: in apply_filter the sepia branch should use Pillow again "
            "(img.convert(\"RGB\", matrix=SEPIA_MATRIX), directly or through a helper called there) "
            "and _sepia_naive(img) should not be called — step 9."
        )
    text = _read_artifact("ex15_comparison.md")
    pair = {}
    for key in ("Before version", "After version"):
        # The whole rest of the line is the value; two different values for one key are ambiguous.
        lines = re.findall(rf"^[ \t>*_-]*{key}[*_ \t]*:[*_ \t]*(.*)$", text, re.M | re.I)
        values = {line.strip(" \t*`") for line in lines}
        if len(values) == 1 and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value := values.pop()):
            pair[key] = value
    if len(text) < 200 or len(pair) < 2 or pair["Before version"] == pair["After version"]:
        raise Fail(
            "profiles/ex15_comparison.md: describe the comparison (min. 200 characters) and give "
            "the compared pair on two lines, e.g. `Before version: v2-fixed` and "
            "`After version: v1-regressed` (two different values, one line per key, only the value after the colon) — step 9."
        )
    since = time.time() - 3600
    for version in (pair["Before version"], pair["After version"]):
        selector = f'service_name="pixelforge",mode="cpu",version="{version}"'
        if _pyroscope_samples(selector, since) == 0:
            raise Fail(
                f"Pyroscope has no cpu samples with version=\"{version}\" from the last hour — "
                "run both versions again (steps 3–9, a restart before each run; if you use new "
                "`version` values, update the pair in your notes) and wait about 20 s after the traffic."
            )
    return (
        "app/images.py: apply_filter has the Pillow sepia call pattern and no _sepia_naive call "
        "(static check, the filter was not run); profiles/ex15_comparison.md gives the pair "
        f"{pair['Before version']} → {pair['After version']}; Pyroscope has cpu samples of both "
        "from the last hour"
    )


def check_ex16() -> str:
    """Ex. 16: the final challenge — your own diagnosis BEFORE checking the key.

    Checks only the form of profiles/ex16_diagnosis.md: min. 200 characters and min. 8
    arrows (`→` or `->`: "symptom → evidence → hypothesis" for each of the 4 symptoms).
    It does not check the content.
    """
    text = _read_artifact("ex16_diagnosis.md")
    arrows = text.count("→") + text.count("->")
    if len(text.strip()) < 200 or arrows < 8:
        raise Fail(
            "profiles/ex16_diagnosis.md: for each of the 4 symptoms write \"symptom → evidence → hypothesis\" "
            f"(min. 8 arrows → or ->, found {arrows}; min. 200 characters)."
        )
    if not (REPO_ROOT / "solutions" / "ex16_answers.md").exists():
        raise Fail("Missing solutions/ex16_answers.md (a course error, please report it).")
    return (
        f"profiles/ex16_diagnosis.md saved ({arrows} arrows, {len(text.strip())} characters; "
        "the form was checked, not the content — compare it with the key yourself)"
    )


CHECKS = {
    "ex01": check_ex01,
    "ex02": check_ex02,
    "ex03": check_ex03,
    "ex04": check_ex04,
    "ex05": check_ex05,
    "ex06": check_ex06,
    "ex07": check_ex07,
    "ex08": check_ex08,
    "ex09": check_ex09,
    "ex10": check_ex10,
    "ex11": check_ex11,
    "ex12": check_ex12,
    "ex13": check_ex13,
    "ex14": check_ex14,
    "ex15": check_ex15,
    "ex16": check_ex16,
}


def run_one(name: str) -> str:
    fn = CHECKS.get(name)
    if fn is None:
        print(f"Unknown exercise: {name}. Available: {', '.join(sorted(CHECKS))}")
        return "UNKNOWN"
    try:
        detail = fn()
        print(f"[PASS] {name}: {detail}")
        return "PASS"
    except Skip as exc:
        print(f"[SKIP] {name}: {exc}")
        return "SKIP"
    except Fail as exc:
        print(f"[FAIL] {name}: {exc}")
        return "FAIL"
    except Exception as exc:  # noqa: BLE001 — an unexpected error must be visible too
        print(f"[FAIL] {name}: unexpected error: {exc!r}")
        return "FAIL"


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)

    arg = sys.argv[1]
    if arg == "--all":
        results = {name: run_one(name) for name in CHECKS}
        print()
        print("=== Summary ===")
        counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
        for name, result in results.items():
            counts[result] = counts.get(result, 0) + 1
        for name, result in results.items():
            print(f"  {name}: {result}")
        print(
            f"Total: {counts.get('PASS', 0)} PASS, {counts.get('FAIL', 0)} FAIL, "
            f"{counts.get('SKIP', 0)} SKIP (out of {len(results)} exercises)"
        )
        if counts.get("FAIL", 0) > 0:
            raise SystemExit(1)
    else:
        result = run_one(arg)
        if result in ("FAIL", "UNKNOWN"):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
