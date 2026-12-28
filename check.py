#!/usr/bin/env python3
"""check.py — maszynowa weryfikacja kryteriów „done" dla kursu pyprof.

Użycie:
    python check.py ex01        # sprawdza kryteria ćwiczenia 1
    python check.py --all       # sprawdza wszystkie zaimplementowane ćwiczenia

Dwa rodzaje asercji:
  - PLIKOWE / statyczne (grep po app/*.py, istnienie plików w profiles/) —
    działają zawsze, nie wymagają uruchomionej aplikacji ani Dockera.
  - SIECIOWE (HTTP do aplikacji :8040 i/lub Pyroscope :4040) — jeśli serwis
    nie odpowiada w ciągu 2s, wynik to SKIP (nie FAIL) — brak infrastruktury
    nie jest tym samym co niezaliczone ćwiczenie.

Kryteria niesprawdzalne maszynowo (np. „rozumiesz dlaczego") zostają tylko
w treści ćwiczeń, nie tutaj.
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
    """Podnoszona, gdy asercja wymaga niedostępnej infrastruktury (nie FAIL)."""


class Fail(Exception):
    """Podnoszona, gdy asercja wykonała się, ale kryterium nie jest spełnione."""


# --- pomocnicze --------------------------------------------------------------


def _read(path: Path) -> str:
    if not path.exists():
        raise Fail(f"Brak pliku: {path.relative_to(REPO_ROOT)}")
    return path.read_text(encoding="utf-8")


def _read_artifact(name: str) -> str:
    """Treść artefaktu z profiles/ — musi istnieć, nie być pusta ani szablonem."""
    path = PROFILES_DIR / name
    _file_nonempty(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if "PLACEHOLDER" in text:
        raise Fail(f"profiles/{name} zawiera PLACEHOLDER — zapisz własny wynik.")
    return text


def _file_nonempty(path: Path) -> None:
    if not path.exists():
        raise Fail(
            f"Brak pliku {path.relative_to(REPO_ROOT)} — wygeneruj go zgodnie "
            f"z krokami ćwiczenia."
        )
    if path.stat().st_size == 0:
        raise Fail(f"Plik {path.relative_to(REPO_ROOT)} jest pusty.")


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
        raise Skip(f"Niedostępne: {url} ({exc})")
    try:
        parsed = json.loads(payload) if payload else {}
    except json.JSONDecodeError:
        parsed = {}
    return {"status": status, "body": parsed}


def _health() -> dict:
    """GET /health — 200 i JSON ze stanem aplikacji (pid, started_at, profiling)."""
    resp = _http_json("GET", f"{APP_BASE_URL}/health")
    if resp["status"] != 200:
        raise Fail(f"GET /health → HTTP {resp['status']}, oczekiwano 200")
    return resp["body"]


def _pyroscope_samples(selector: str, since: float) -> int:
    """Łączna wartość profilu (`numTicks`) w Pyroscope od chwili `since` (epoka, sekundy).

    Pytamy o okno OD STARTU APLIKACJI (najwyżej ostatnia godzina), a nie
    ogólnie o „ostatnią godzinę" — Pyroscope pamięta dane z wcześniejszych
    uruchomień (także z rozwiązań), które nie mogą się liczyć. Zapytanie
    filtruje po oknie czasu i etykietach, nie po procesie ani trybie profilera:
    próbki innego procesu tej samej usługi wysłane w tym oknie też by się liczyły.
    Wartość w jednostkach profilu (ns zagregowanej wagi próbek), nie liczba
    próbek; 0 = brak danych.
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
    except urllib.error.HTTPError as exc:  # przed URLError: HTTPError to jego podklasa
        raise Fail(f"Pyroscope render → HTTP {exc.code}")
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise Skip(f"Niedostępne: {url} ({exc})")
    return int(body.get("flamebearer", {}).get("numTicks", 0))


# --- asercje per ćwiczenie -----------------------------------------------


def check_ex01() -> str:
    """Ćw. 01: init_profiling — aplikacja wysyła próbki do Pyroscope."""
    health = _health()
    if not health.get("profiling", {}).get("configured"):
        raise Fail(
            "GET /health: profiling.configured = false — init_profiling() "
            "nie zadziałało (szkielet z TODO?). Zaimplementuj je w "
            "app/profiling.py i zrestartuj aplikację."
        )
    ticks = _pyroscope_samples('service_name="pixelforge"', health["started_at"])
    if ticks == 0:
        raise Fail(
            "Pyroscope nie ma próbek service_name='pixelforge' z okna od startu "
            "aplikacji (najwyżej ostatnia godzina). Wygeneruj ruch (python loadgen.py "
            "--duration 20 --concurrency 3) i poczekaj ok. 15-20 s, aż próbki dojdą."
        )
    return (
        "/health: profiling.configured; Pyroscope ma próbki pixelforge z okna "
        "od startu aplikacji (najwyżej ostatnia godzina) "
        f"({ticks / 1e9:.2f} s zagregowanej wagi próbek)"
    )


def check_ex02() -> str:
    """Ćw. 02: py-spy top/dump na żywym procesie — zapisany snapshot."""
    text = _read_artifact("ex02_dump.txt")
    if "Thread" not in text or "app/" not in text:
        raise Fail(
            "profiles/ex02_dump.txt nie wygląda jak wynik `py-spy dump --locals` "
            "z aplikacji pixelforge (brak słowa 'Thread' i/lub ścieżek 'app/'). "
            "Zrób zrzut, póki loadgen jeszcze generuje ruch — po jego zakończeniu "
            "wątki czekają poza kodem app/."
        )
    return (
        "profiles/ex02_dump.txt: wygląda na zrzut stosów wątków z ramkami app/ "
        "(heurystyka treści — 'Process <pid>' porównaj z /health samodzielnie)"
    )


def check_ex03() -> str:
    """Ćw. 03: cProfile + snakeviz — zapisany profil .prof."""
    path = PROFILES_DIR / "ex03_sepia.prof"
    _file_nonempty(path)
    try:
        stats = pstats.Stats(str(path))
    except Exception as exc:  # noqa: BLE001
        raise Fail(f"profiles/ex03_sepia.prof nie jest poprawnym plikiem cProfile: {exc!r}")
    if not any(func[2] == "_sepia_naive" for func in stats.stats):
        raise Fail("W profiles/ex03_sepia.prof nie ma funkcji _sepia_naive — profilujesz złą ścieżkę.")
    return "profiles/ex03_sepia.prof: poprawny cProfile, widać _sepia_naive"


def check_ex04() -> str:
    """Ćw. 04: tag_wrapper — tagi per-endpoint widoczne w Pyroscope."""
    health = _health()
    ticks = _pyroscope_samples('service_name="pixelforge",endpoint=~".+"', health["started_at"])
    if ticks == 0:
        raise Fail(
            "Pyroscope nie ma próbek pixelforge z tagiem 'endpoint' z okna od startu "
            "aplikacji (najwyżej ostatnia godzina) — sprawdź tag_wrapper() w "
            "app/profiling.py i wygeneruj ruch "
            "(python loadgen.py --duration 15) PO restarcie aplikacji."
        )
    return (
        "Pyroscope ma próbki pixelforge z tagiem 'endpoint' z okna od startu "
        "aplikacji (najwyżej ostatnia godzina) "
        f"({ticks / 1e9:.2f} s zagregowanej wagi próbek)"
    )


def _sepia_fixed() -> bool:
    """Czy app/images.py liczy sepię przez Pillow (ćwiczenia 05 i 15), na podstawie kodu.

    True, gdy `apply_filter` (wprost albo w wołanej tam funkcji pomocniczej) zawiera
    wywołanie `.convert(..., matrix=SEPIA_MATRIX)` i nic w module nie woła
    `_sepia_naive`. Komentarze i docstringi się nie liczą; sama funkcja może zostać.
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
    """Ćw. 05: naprawa naiwnej sepii — Image.convert(matrix=...) zamiast pętli."""
    if not _sepia_fixed():
        raise Fail(
            "app/images.py wciąż liczy sepię naiwną pętlą Pythona — zamień "
            "wywołanie _sepia_naive(img) na img.convert(\"RGB\", "
            "matrix=SEPIA_MATRIX) (patrz solutions/filters_fragmenty.py)."
        )
    return "app/images.py: filtr sepia liczony przez Image.convert(matrix=...)"


def check_ex06() -> str:
    """Ćw. 06: mikrobenchmarki timeit — zapisane wyniki."""
    text = _read_artifact("ex06_timeit.txt")
    if len(re.findall(r"loops?, best of", text)) < 2:
        raise Fail("profiles/ex06_timeit.txt: oczekiwano dwóch wyników `python -m timeit` (naiwna i Pillow).")
    return "profiles/ex06_timeit.txt: dwa wyniki timeit (naiwna vs Pillow)"


def check_ex07() -> str:
    """Ćw. 07: tracemalloc przez /debug/memory (dwa wywołania, drugie musi mieć dane)."""
    first = _http_json("GET", f"{APP_BASE_URL}/debug/memory")
    if first["status"] == 501:
        raise Fail("GET /debug/memory → 501: profiling.py jeszcze niezaimplementowane")
    if first["status"] != 200:
        raise Fail(f"GET /debug/memory → HTTP {first['status']}, oczekiwano 200")
    resp = _http_json("GET", f"{APP_BASE_URL}/debug/memory")
    if resp["status"] != 200:
        raise Fail(f"Drugie GET /debug/memory → HTTP {resp['status']}, oczekiwano 200")
    top = resp["body"].get("top_allocations", [])
    if not top:
        raise Fail(
            "Drugie GET /debug/memory zwróciło pustą listę top_allocations — "
            "get_memory_snapshot() powinno przy pierwszym wywołaniu włączyć śledzenie "
            "(start_memory_tracking()), a gdy śledzenie działa, zrobić migawkę."
        )
    if not {"file", "line", "size_kb", "count"} <= set(top[0]):
        raise Fail(f"Pozycja top_allocations ma złe pola: {top[0]}")
    return f"GET /debug/memory → 200, {len(top)} pozycji top_allocations"


def _thumbnail_cache_limit(images) -> int:
    """Zadeklarowana pojemność użytego wariantu.

    Przy functools.lru_cache na get_thumbnail: maxsize dekoratora
    (MAX_THUMBNAIL_CACHE_ITEMS jest wtedy pomijane). Przy ręcznym słowniku:
    MAX_THUMBNAIL_CACHE_ITEMS.
    """
    info = getattr(images.get_thumbnail, "cache_info", None)
    if callable(info):
        limit, source = info().maxsize, "maxsize functools.lru_cache"
    else:
        limit, source = getattr(images, "MAX_THUMBNAIL_CACHE_ITEMS", None), "MAX_THUMBNAIL_CACHE_ITEMS"
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise Fail(
            f"app/images.py nie deklaruje dodatniego limitu cache ({source} = {limit!r}) — zdefiniuj "
            "MAX_THUMBNAIL_CACHE_ITEMS (krok 7) albo użyj functools.lru_cache(maxsize=N)."
        )
    return limit


def _thumbnail_cache_entries(images) -> int:
    """Liczba wpisów użytego wariantu.

    Przy functools.lru_cache: cache_info().currsize, a THUMBNAIL_CACHE musi zostać
    pusty — słownik nadal zapełniany obok dekoratora to drugi cache
    (odpowiedź 3). Przy ręcznym słowniku: len(THUMBNAIL_CACHE).
    """
    cache = getattr(images, "THUMBNAIL_CACHE", None)
    info = getattr(images.get_thumbnail, "cache_info", None)
    if callable(info):
        if cache is not None and len(cache) > 0:
            raise Fail(
                f"get_thumbnail używa functools.lru_cache, ale THUMBNAIL_CACHE nadal dostał wpisy ({len(cache)}) "
                "— przy dekoratorze usuń słownik z ciała funkcji (odpowiedź 3)."
            )
        return info().currsize
    if cache is None:
        raise Fail("app/images.py: nie ma ani THUMBNAIL_CACHE, ani get_thumbnail.cache_info() — nie da się policzyć wpisów.")
    return len(cache)


def _bounded_thumbnail_cache() -> str:
    """Wypełnia cache miniatur W PROCESIE check.py i liczy jego wpisy (W1).

    Test jest behawioralny (wywołuje get_thumbnail z większą liczbą różnych kluczy niż
    limit), więc nie oszuka go nazwa w komentarzu. Dwa opisane warianty testuje
    osobno: dla functools.lru_cache odczytuje limit i liczbę wpisów dekoratora
    i sprawdza, czy THUMBNAIL_CACHE nie jest nadal zapełniany; dla ręcznego słownika
    odczytuje MAX_THUMBNAIL_CACHE_ITEMS i len(THUMBNAIL_CACHE) i sprawdza, który klucz
    zostaje zastąpiony po zapełnieniu. Obrazy próbne leżą w prywatnym katalogu
    tymczasowym, więc uploady aplikacji zostają nietknięte.
    """
    import importlib
    import tempfile

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    try:
        images = importlib.import_module("app.images")
        from PIL import Image
    except Exception as exc:  # noqa: BLE001
        raise Fail(f"Nie można zaimportować app.images: {exc!r}")
    config = importlib.import_module("app.config")
    limit = _thumbnail_cache_limit(images)
    sizes = range(32, 385)  # rozmiary, które losuje loadgen
    target = max(1000, limit + 200)
    n_images = -(-target // len(sizes))
    if n_images > 30:
        raise Fail(f"Limit cache ({limit}) jest za duży dla tego sprawdzenia (najwyżej ok. 10000 wpisów).")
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
                raise Fail(f"images.get_thumbnail rzuciło wyjątek: {exc!r}")
            if again != first:
                raise Fail("get_thumbnail zwróciło różne bajty dla tego samego (image_id, size).")
            entries = _thumbnail_cache_entries(images)
            if entries > limit:
                raise Fail(
                    f"Po {len(keys)} różnych kluczach (image_id, size) cache ma {entries} wpisów, "
                    f"więcej niż jego limit {limit} — nie widać evikcji (patrz solutions/images_fragmenty.py)."
                )
            if entries < limit:
                raise Fail(
                    f"Po {len(keys)} różnych kluczach (image_id, size) cache ma {entries} wpisów, "
                    f"mniej niż jego limit {limit} — powinien zapełnić się do limitu, a potem usuwać wpisy."
                )
            order = ""
            manual = not callable(getattr(images.get_thumbnail, "cache_info", None))
            if manual and isinstance(cache, dict) and limit == 1:
                # Limit 1: nowy klucz ma zastąpić stary, a nie sam wypaść.
                cache.clear()
                images.get_thumbnail(*keys[0])
                images.get_thumbnail(*keys[1])
                if keys[1] not in cache or keys[0] in cache or len(cache) != 1:
                    raise Fail(
                        "Evikcja zostawia stary wpis: przy limicie 1 nowy klucz powinien zastąpić "
                        "poprzedni (popitem(last=False) usuwa najdawniej użyty)."
                    )
                order = ", zastąpienie sprawdzone"
            elif manual and isinstance(cache, dict):
                # LRU: zapełnij do limitu, traf w najstarszy wpis, dodaj nowy klucz: wypada drugi najstarszy.
                cache.clear()
                for key in keys[:limit]:
                    images.get_thumbnail(*key)
                images.get_thumbnail(*keys[0])
                images.get_thumbnail(*keys[limit])
                if keys[limit] not in cache or keys[0] not in cache or keys[1] in cache or len(cache) != limit:
                    raise Fail(
                        "Evikcja nie jest LRU: po trafieniu w najstarszy wpis następny nowy klucz "
                        "powinien usunąć drugi najstarszy, a nie ten właśnie użyty (move_to_end przy trafieniu)."
                    )
                order = ", kolejność LRU sprawdzona"
            return f"{len(keys)} różnych kluczy → wpisów: {entries} (limit {limit}){order}"
        finally:
            config.UPLOAD_DIR = upload_dir


def _read_memray_leaks_report(name: str) -> str:
    """Szuka znaczników raportu memray --leaks: tytułu raportu i ścieżki app/images.py.

    Nie weryfikuje stosów alokacji — to sprawdzenie w przeglądarce.
    """
    path = PROFILES_DIR / name
    _file_nonempty(path)
    html = path.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"<title>memray - [^<]*report \(memory leaks\)</title>", html):
        raise Fail(
            f"profiles/{name} nie jest raportem memray wygenerowanym z --leaks — "
            "zapisz `memray flamegraph --leaks` z ruchu na miniaturach (stan PRZED naprawą)."
        )
    if not re.search(r"app[/\\]+images\.py", html):
        raise Fail(f"profiles/{name}: raport memray nie wspomina app/images.py.")
    return html


def check_ex08() -> str:
    """Ćw. 08: naprawa cache THUMBNAIL_CACHE bez limitu (W1) + memray --leaks.

    Sprawdzenie raportu dopasowuje tylko znaczniki (tytuł raportu --leaks i ścieżkę
    app/images.py); nie weryfikuje stosów alokacji ani nie ustala, kiedy i przy
    jakim ruchu raport nagrano.
    """
    _read_memray_leaks_report("ex08_leak.html")
    result = _bounded_thumbnail_cache()
    return f"profiles/ex08_leak.html: znaleziono znaczniki raportu memray --leaks; cache miniatur ograniczony: {result}"


def _live_pipeline_growth(requests: int = 30) -> dict:
    """Uruchamia W PROCESIE check.py żądania potoku (W1b) i liczy, co zostaje przy życiu.

    Dla każdego presetu: `requests` identycznych żądań na obrazie próbnym, potem
    `requests` żądań na uszkodzonym obrazie próbnym (każde rzuca wyjątek w apply_pipeline
    już po zbudowaniu grafu). Obrazy próbne leżą w prywatnym katalogu tymczasowym, więc
    pliki wgrane do aplikacji zostają nietknięte. Zwraca liczbę żywych FilterPipeline
    i przyrost szyny EVENTS po wszystkich żądaniach.

    Test jest behawioralny (liczy żywe obiekty przez gc), więc nie da się go
    oszukać komentarzem ani docstringiem w kodzie, i nie wymaga działającej aplikacji.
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
        raise Fail(f"Nie da się zaimportować app.images / app.pipeline: {exc!r}")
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
                        raise Fail(f"images.apply_pipeline('ex09check', {preset!r}) rzuciło wyjątek: {exc!r}")
                for _ in range(requests):
                    try:
                        images.apply_pipeline("ex09broken", preset)
                    except Exception:  # noqa: BLE001 — oczekiwane: obrazu nie da się zdekodować
                        pass
                    else:
                        raise Fail("images.apply_pipeline przyjęło uszkodzony obraz — ścieżka błędu nie została sprawdzona.")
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
    """Szuka znaczników raportu memray --leaks: tytułu raportu i `apply_pipeline`.

    Przyjmuje też raport zrobiony z --no-web. Nie sprawdza stosów alokacji ani tego,
    kiedy raport nagrano (raport nagrany po naprawie ma te same znaczniki) — to
    sprawdzenie w przeglądarce.
    """
    path = PROFILES_DIR / name
    _file_nonempty(path)
    html = path.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"<title>memray - [^<]*report \(memory leaks\)</title>", html):
        raise Fail(
            f"profiles/{name} nie jest raportem memray wygenerowanym z --leaks — "
            "zapisz `memray flamegraph --leaks` z ruchu na /pipeline (stan PRZED naprawą)."
        )
    if "apply_pipeline" not in html:
        raise Fail(
            f"profiles/{name}: raport memray nie wspomina apply_pipeline — "
            "nagraj go przy ruchu na /pipeline (krok 5)."
        )
    return html


def _report_concatenates(src: str) -> bool:
    """True, jeśli `generate_batch_report` w app/reports.py używa `x += …` (★ Bonus B zostawiony).

    Czyta kod, nie docstringi i komentarze (te celowo wspominają `report +=`).
    """
    import ast

    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        raise Fail(f"app/reports.py się nie parsuje: {exc}")
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "generate_batch_report":
            return any(isinstance(n, ast.AugAssign) and isinstance(n.op, ast.Add) for n in ast.walk(node))
    raise Fail("app/reports.py: brak funkcji generate_batch_report.")


def check_ex09() -> str:
    """Ćw. 09: naprawa wycieku W1b (graf per żądanie rejestrowany w EVENTS) + notatki z diagnozy.

    Sprawdzenie zachowania przyjmuje naprawę A (współdzielony graf na preset) i naprawę B
    (wyrejestrowanie w finally). Sprawdzenie raportu porównuje tylko znaczniki; nie odróżni
    raportu nagranego przed naprawą od nagranego po niej.
    """
    result = _live_pipeline_growth(30)
    presets, requests, live, subscribers = result["presets"], result["requests"], result["live"], result["subscribers"]
    limit = len(presets)
    # Stała, nie funkcja liczby żądań: współdzielony graf = 1 na preset, unsubscribe w finally = 0.
    if live > limit or subscribers > limit:
        raise Fail(
            f"Po {requests} identycznych żądaniach na preset ({', '.join(presets)}) i {requests} zakończonych błędem "
            f"żywych FilterPipeline: {live}, a szyna EVENTS urosła o {subscribers} nasłuchujących "
            f"(dozwolone najwyżej {limit}, po jednym na preset) — graf wciąż wycieka, może na ścieżce błędu? "
            f"Napraw w app/images.py (patrz solutions/pipeline_fragmenty.py)."
        )
    if result["bus"] != "EventBus":
        raise Fail(
            f"app/pipeline.py: EVENTS to {result['bus']}, a nie oryginalna EventBus — "
            "przywróć ją po ★ Bonusie A (słaba szyna maskuje wyciek zamiast go naprawić)."
        )
    _read_memray_pipeline_leaks_report("ex09_leak.html")
    src = _read(APP_DIR / "reports.py")
    if _report_concatenates(src):
        raise Fail("app/reports.py ma konkatenację `+=` w pętli w generate_batch_report — przywróć listę + join (★ W7).")
    notes = _read_artifact("ex09_notes.md")
    missing = [w for w in ("get_referrers", "EVENTS") if w not in notes]
    if len(notes) < 200 or missing:
        raise Fail(
            "profiles/ex09_notes.md: zapisz liczby (RSS/liczba instancji przed i po), łańcuch referencji z "
            "gc.get_referrers do EVENTS i uzasadnienie wyboru naprawy (min. 200 znaków; słowa "
            f"`get_referrers` i `EVENTS`){'; brakuje: ' + ', '.join(missing) if missing else ''}."
        )
    fix = "współdzielony graf (A)" if live == limit else "wyrejestrowanie (B)" if live == 0 else "ograniczone"
    return (
        f"po {requests} identycznych + {requests} zakończonych błędem żądaniach na preset: żywych FilterPipeline: {live}, "
        f"szyna +{subscribers} ({fix}); ex09_leak.html ma znaczniki raportu memray --leaks; ex09_notes.md zapisane"
    )


def check_ex10() -> str:
    """Ćw. 10: GIL — porównanie threads vs processes (gil_demo.py)."""
    text = _read_artifact("ex10_gil_notes.txt")
    lines = text.lower().splitlines()
    missing = [
        mode for mode in ("sequential", "threads", "processes")
        if not any(mode in line and re.search(r"\d+[.,]\d+", line) for line in lines)
    ]
    if missing:
        raise Fail(
            "profiles/ex10_gil_notes.txt: oczekiwano jednego wiersza na tryb (sequential, "
            "threads, processes) z jego czasem z częścią dziesiętną, np. "
            f"'sequential: <Czas> s'. Brakuje: {', '.join(missing)}."
        )
    numbers = re.findall(r"\d+[.,]\d+", text)
    return f"profiles/ex10_gil_notes.txt: {len(numbers)} liczb, liczba z częścią dziesiętną w wierszu każdego z trzech trybów"


def check_ex11() -> str:
    """Ćw. 11: tryb wall-clock wybrany przy starcie — próbki z tagiem tryb=wall."""
    health = _health()
    prof = health.get("profiling", {})
    if not prof.get("configured"):
        raise Fail("GET /health: profiling.configured = false — najpierw ćwiczenie 01.")
    if not prof.get("wall"):
        raise Fail(
            "Aplikacja działa w trybie CPU (profiling.wall = false). Uruchom ją "
            "ponownie z PYROSCOPE_WALL=1 (tryb wybiera się przy starcie procesu) "
            "i upewnij się, że init_profiling() obsługuje parametr `wall`."
        )
    ticks = _pyroscope_samples('service_name="pixelforge",tryb="wall"', health["started_at"])
    if ticks == 0:
        raise Fail(
            "Brak próbek z tagiem tryb=wall od startu procesu — init_profiling() "
            "powinno dodać tag tryb=wall i oncpu=False, gil_only=False. "
            "Wygeneruj ruch i poczekaj ok. 15-20 s."
        )
    return f"/health: tryb wall; Pyroscope ma próbki tryb=wall od startu procesu ({ticks / 1e9:.1f} s zagregowanej wagi próbek)"


def check_ex12() -> str:
    """Ćw. 12: naprawa W3a — współdzielony httpx.AsyncClient."""
    fetch_src = _read(APP_DIR / "fetch.py")
    main_src = _read(APP_DIR / "main.py")
    if "async with httpx.AsyncClient() as client:" in fetch_src:
        raise Fail(
            "app/fetch.py wciąż tworzy nowego httpx.AsyncClient() per wywołanie "
            "— przenieś klienta do app.state (patrz solutions/fetch_fragmenty.py)."
        )
    if "http_client" not in main_src:
        raise Fail(
            "app/main.py: nie widać współdzielonego klienta w app.state "
            "(oczekiwano np. app.state.http_client w lifespan)."
        )
    return "Brak httpx.AsyncClient() per-request; klient współdzielony w app.state"


def check_ex13() -> str:
    """Ćw. 13: naprawa W3b — fetch_batch równolegle przez asyncio.gather."""
    src = _read(APP_DIR / "fetch.py")
    # Uwaga: NIE wystarczy szukać substringu "asyncio.gather" — występuje też
    # w docstringu jako opis naprawy (fałszywy PASS na niezmienionym kodzie).
    # Szukamy REALNEGO wywołania (await ... asyncio.gather().
    if not re.search(r"await\s+asyncio\.gather\(", src):
        raise Fail(
            "app/fetch.py: fetch_batch wciąż pobiera URL-e sekwencyjnie w pętli "
            "for — zamień na `await asyncio.gather(...)` (patrz "
            "solutions/fetch_fragmenty.py)."
        )
    return "app/fetch.py: fetch_batch używa asyncio.gather"


def check_ex14() -> str:
    """Ćw. 14: naprawa W4 — bufor + jeden zapis/fsync zamiast fsync per chunk.

    Test działania, nie szukanie tekstu: save_bytes zapisuje plik testowy 2 MiB w katalogu
    tymczasowym, a my liczymy wywołania os.fsync (W4 robi jedno na każdy kawałek 8 KiB,
    naprawa najwyżej jedno; brak fsync też przechodzi, zob. docstring save_bytes).
    """
    import importlib
    import os
    import tempfile

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    try:
        storage = importlib.import_module("app.storage")
    except Exception as exc:  # noqa: BLE001
        raise Fail(f"Nie da się zaimportować app.storage: {exc!r}")
    data = os.urandom(2 * 1024 * 1024)  # większy niż każdy plik korpusu (≤ 1,5 MB)
    calls = 0
    real_fsync = os.fsync

    def counting_fsync(fd: int) -> None:
        nonlocal calls
        calls += 1
        real_fsync(fd)

    # każda nazwa, pod którą app.storage trzyma os.fsync (też `from os import fsync as ...`)
    aliases = [name for name, value in vars(storage).items() if value is real_fsync]
    with tempfile.TemporaryDirectory(prefix="ex14check-") as tmp:
        path = Path(tmp) / "ex14check.bin"
        os.fsync = counting_fsync
        for name in aliases:
            setattr(storage, name, counting_fsync)
        try:
            storage.save_bytes(path, data)
        except Exception as exc:  # noqa: BLE001
            raise Fail(f"app/storage.py: save_bytes rzuciło wyjątek: {exc!r}")
        finally:
            os.fsync = real_fsync
            for name in aliases:
                setattr(storage, name, real_fsync)
        written = path.read_bytes() if path.exists() else b""
    if len(written) != len(data):
        raise Fail(
            f"app/storage.py: save_bytes zapisało {len(written)} B zamiast {len(data)} B, "
            "które dostało — plik musi zawierać dokładnie te dane."
        )
    if written != data:
        raise Fail(
            "app/storage.py: save_bytes zapisało właściwą liczbę bajtów, ale nie te dane, "
            "które dostało — plik musi zawierać dokładnie te dane."
        )
    if calls > 1:
        raise Fail(
            f"app/storage.py: save_bytes wywołało fsync {calls} razy dla jednego pliku 2 MiB "
            "— zapisz całość jednym f.write(data) i wywołaj fsync najwyżej raz, na końcu "
            "(patrz solutions/storage_fragmenty.py)."
        )
    return f"app/storage.py: save_bytes zapisuje dane poprawnie, najwyżej jeden fsync na plik ({calls} dla pliku 2 MiB)"


def check_ex15() -> str:
    """Ćw. 15: porównanie profili w czasie (tag version).

    Statyczna kontrola naprawy sepii: w `apply_filter` (wprost albo w funkcji
    pomocniczej tam wołanej) wzorzec wywołania `.convert(..., matrix=SEPIA_MATRIX)` i
    brak wywołania `_sepia_naive` w całym module (wywołania, nie komentarze ani
    docstringi). Filtra nie uruchamia. Potem notatka: porównana para w wierszach
    `Before version: …` i `After version: …` oraz próbki cpu dokładnie tej pary w
    Pyroscope z ostatniej godziny. Nie sprawdza, czy wnioski w notatce są trafne.
    """
    if not _sepia_fixed():
        raise Fail(
            "app/images.py: w apply_filter gałąź sepia powinna znów używać Pillow "
            "(img.convert(\"RGB\", matrix=SEPIA_MATRIX), wprost albo przez wołaną tam funkcję pomocniczą) "
            "i nie wołać _sepia_naive(img) — krok 9."
        )
    text = _read_artifact("ex15_comparison.md")
    pair = {}
    for key in ("Before version", "After version"):
        # Wartością jest cała reszta wiersza; dwie różne wartości jednego klucza są niejednoznaczne.
        lines = re.findall(rf"^[ \t>*_-]*{key}[*_ \t]*:[*_ \t]*(.*)$", text, re.M | re.I)
        values = {line.strip(" \t*`") for line in lines}
        if len(values) == 1 and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value := values.pop()):
            pair[key] = value
    if len(text) < 200 or len(pair) < 2 or pair["Before version"] == pair["After version"]:
        raise Fail(
            "profiles/ex15_comparison.md: opisz porównanie (min. 200 znaków) i podaj porównaną "
            "parę w dwóch wierszach, np. `Before version: v2-fixed` i "
            "`After version: v1-regressed` (dwie różne wartości, jeden wiersz na klucz, po dwukropku sama wartość) — krok 9."
        )
    since = time.time() - 3600
    for version in (pair["Before version"], pair["After version"]):
        selector = f'service_name="pixelforge",tryb="cpu",version="{version}"'
        if _pyroscope_samples(selector, since) == 0:
            raise Fail(
                f"Pyroscope nie ma próbek cpu z version=\"{version}\" z ostatniej godziny — "
                "przeprowadź oba przebiegi ponownie (kroki 3–9, restart przed każdym; jeśli używasz "
                "nowych wartości `version`, popraw parę w notatce) i odczekaj ok. 20 s po ruchu."
            )
    return (
        "app/images.py: apply_filter ma wzorzec wywołania Pillow dla sepii i nie woła _sepia_naive "
        "(kontrola statyczna, filtr nie był uruchamiany); profiles/ex15_comparison.md podaje parę "
        f"{pair['Before version']} → {pair['After version']}; Pyroscope ma próbki cpu obu "
        "z ostatniej godziny"
    )


def check_ex16() -> str:
    """Ćw. 16: finałowy challenge — własna diagnoza PRZED sprawdzeniem klucza.

    Sprawdza tylko formę profiles/ex16_diagnosis.md: min. 200 znaków i min. 8 strzałek
    (`→` albo `->`: „objaw → ślad → hipoteza" dla każdego z 4 objawów). Treści nie
    sprawdza.
    """
    text = _read_artifact("ex16_diagnosis.md")
    arrows = text.count("→") + text.count("->")
    if len(text.strip()) < 200 or arrows < 8:
        raise Fail(
            "profiles/ex16_diagnosis.md: dla każdego z 4 objawów zapisz „objaw → ślad → hipoteza\" "
            f"(min. 8 strzałek → albo ->, jest {arrows}; min. 200 znaków)."
        )
    if not (REPO_ROOT / "solutions" / "ex16_odpowiedzi.md").exists():
        raise Fail("Brak solutions/ex16_odpowiedzi.md (błąd budowy kursu, zgłoś).")
    return (
        f"profiles/ex16_diagnosis.md zapisany ({arrows} strzałek, {len(text.strip())} znaków; "
        "sprawdzona forma, nie treść — porównaj ją sam z kluczem)"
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
        print(f"Nieznane ćwiczenie: {name}. Dostępne: {', '.join(sorted(CHECKS))}")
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
    except Exception as exc:  # noqa: BLE001 — nieoczekiwany błąd też ma być widoczny
        print(f"[FAIL] {name}: nieoczekiwany błąd: {exc!r}")
        return "FAIL"


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)

    arg = sys.argv[1]
    if arg == "--all":
        results = {name: run_one(name) for name in CHECKS}
        print()
        print("=== Podsumowanie ===")
        counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
        for name, result in results.items():
            counts[result] = counts.get(result, 0) + 1
        for name, result in results.items():
            print(f"  {name}: {result}")
        print(
            f"Razem: {counts.get('PASS', 0)} PASS, {counts.get('FAIL', 0)} FAIL, "
            f"{counts.get('SKIP', 0)} SKIP (na {len(results)} ćwiczeń)"
        )
        if counts.get("FAIL", 0) > 0:
            raise SystemExit(1)
    else:
        result = run_one(arg)
        if result in ("FAIL", "UNKNOWN"):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
