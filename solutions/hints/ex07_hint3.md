# ex07 — hint 3: Pseudokod / gotowa komenda

```python
import tracemalloc

def start_memory_tracking():
    if not tracemalloc.is_tracing():
        tracemalloc.start()

def get_memory_snapshot(top_n=10):
    if not tracemalloc.is_tracing():
        start_memory_tracking()      # pierwsze wywołanie tylko włącza śledzenie
        return []
    stats = tracemalloc.take_snapshot().statistics("lineno")[:top_n]
    return [
        {"file": s.traceback[0].filename, "line": s.traceback[0].lineno,
         "size_kb": round(s.size / 1024, 1), "count": s.count}
        for s in stats
    ]
```
Polecenia: `curl -s 127.0.0.1:8040/debug/memory` (włącza), ruch
`python loadgen.py --scenario thumbnails --duration 20 -c 5`, potem
`curl -s '127.0.0.1:8040/debug/memory?top_n=5' | python -m json.tool`.
Szukaj `app/images.py` — linii `getvalue()` w `get_thumbnail` (tam zwykle
przydzielono blok pamięci z bajtami albo ostatnio zmieniono jego rozmiar),
nie linii z przypisaniem do cache. Jeśli nie ma jej w top 5, poproś o więcej
wierszy (np. `top_n=20`).
Pełne rozwiązanie: `solutions/ex07_profiling.py`.
