"""solutions/pipeline_fragmenty.py — naprawy wycieku W1b (ćwiczenie 09).

To NIE jest plik do podmiany 1:1 — fragmenty do ręcznego przeniesienia do
app/images.py (A, B) albo app/pipeline.py (C). Importy jak w app/images.py
(`BytesIO`, `threading`, `from . import pipeline`).

Przyczyna: `apply_pipeline` buduje `FilterPipeline` przy każdym żądaniu, a
konstruktor robi `EVENTS.subscribe(self.on_progress)`. Metoda związana trzyma
`self`, więc globalna lista nasłuchujących trzyma przy życiu każdy graf.

Dwie naprawy (A = główna, B = lokalna), C = wariant B przeniesiony do szyny.
"""

from __future__ import annotations

import threading
from io import BytesIO

from app import pipeline  # w app/images.py: `from . import pipeline`
from app.images import _image_path

# --- A. Naprawa architektoniczna (GŁÓWNA): graf budowany RAZ, współdzielony ----
# Żądania nie odczytują z potoku stanu z powrotem (obraz i wynik są lokalne w `run`;
# `last_output` każde żądanie nadpisuje, a `steps_seen` liczy dalej przez kolejne żądania),
# więc jeden egzemplarz na preset obsłuży wszystkie żądania. Rejestruje się w
# szynie raz — liczba nasłuchujących jest stała.

_PIPELINES: dict[str, "pipeline.FilterPipeline"] = {}
_PIPELINES_LOCK = threading.Lock()


def _get_pipeline(preset: str) -> "pipeline.FilterPipeline":
    pipe = _PIPELINES.get(preset)
    if pipe is None:
        with _PIPELINES_LOCK:  # endpointy `def` działają w puli wątków
            pipe = _PIPELINES.get(preset)
            if pipe is None:
                pipe = _PIPELINES[preset] = pipeline.FilterPipeline(preset)
    return pipe


def apply_pipeline_shared(image_id: str, preset: str) -> tuple[bytes, int]:
    path = _image_path(image_id)
    pipe = _get_pipeline(preset)  # zamiast pipeline.FilterPipeline(preset)
    img = pipeline.load_work_image(path)
    result = pipe.run(img)
    buf = BytesIO()
    result.save(buf, format="JPEG", quality=85)
    return buf.getvalue(), len(pipe.nodes)


# --- B. Naprawa lokalna: wyrejestrowanie w `finally` ------------------------
# Graf nadal powstaje przy każdym żądaniu (koszt budowy zostaje), ale po
# żądaniu znika z szyny, więc refcount spada do zera i graf zostaje zwolniony
# (jego pamięć wraca do alokatora, `00-teoria.md`).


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


# --- C. Wariant B w szynie: słabe referencje (app/pipeline.py) -----------------
# Szyna trzyma `weakref.WeakMethod` zamiast metody związanej — gdy ginie ostatnia
# „zwykła” referencja do `self` nasłuchującego, callback `_drop` usuwa martwy wpis
# z listy. Uwaga: to maskuje brak wyrejestrowania i działa tylko dla metod związanych
# (subskrypcja lambdy albo zwykłej funkcji rzuca TypeError).

import weakref  # noqa: E402


class WeakEventBus:
    def __init__(self) -> None:
        self._subscribers: list[weakref.WeakMethod] = []

    def subscribe(self, callback) -> None:
        self._subscribers.append(weakref.WeakMethod(callback, self._drop))

    def _drop(self, dead_ref) -> None:  # wołane, gdy `self` nasłuchującego umarł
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


# --- Jak zobaczyć „kto trzyma” (krok diagnozy; skrypt z kroku 6 ćwiczenia 09) ---
# Uruchom w procesie, w którym wyciek już nastąpił (krok 6 najpierw woła apply_pipeline
# 50 razy w świeżym procesie). gc.get_referrers podaje tylko bezpośrednio trzymających
# wśród kontenerów śledzonych przez GC; to przejście jedną ścieżką dla jednego obiektu.
def opisz(o) -> str:
    if type(o).__name__ == "method":
        return f"metoda związana {o.__func__.__qualname__}"
    if isinstance(o, dict):
        return f"dict modułu {o['__name__']}" if "__name__" in o else "dict"
    if isinstance(o, (list, tuple, set)):
        return f"{type(o).__name__} (len {len(o)})"
    return type(o).__name__


def kto_trzyma(obj, maks_glebokosc: int = 6):
    """BFS po gc.get_referrers: od obj w górę, aż do słownika modułu aplikacji."""
    import gc

    kolejka, odwiedzone = [[obj]], {id(obj)}
    while kolejka:
        sciezka = kolejka.pop(0)
        if len(sciezka) > maks_glebokosc:
            continue
        for ref in gc.get_referrers(sciezka[-1]):
            if type(ref).__name__ == "frame" or id(ref) in odwiedzone or ref is kolejka or ref is sciezka:
                continue
            odwiedzone.add(id(ref))
            if isinstance(ref, dict) and ref.get("__name__", "").startswith("app."):
                return sciezka + [ref]
            kolejka.append(sciezka + [ref])
    return None


def wypisz_kto_trzyma() -> None:
    import gc

    zywe = [o for o in gc.get_objects() if type(o) is pipeline.FilterPipeline]
    print("żywe FilterPipeline:", len(zywe), "| nasłuchujący EVENTS:", len(pipeline.EVENTS))
    if zywe:
        sciezka = kto_trzyma(zywe[0])
        print(" ← ".join(opisz(x) for x in sciezka) if sciezka else "nie znaleziono ścieżki do modułu app")
