# ex07 — hint 3: Pseudocode / ready-made command

```python
import tracemalloc

def start_memory_tracking():
    if not tracemalloc.is_tracing():
        tracemalloc.start()

def get_memory_snapshot(top_n=10):
    if not tracemalloc.is_tracing():
        start_memory_tracking()      # the first call only turns tracking on
        return []
    stats = tracemalloc.take_snapshot().statistics("lineno")[:top_n]
    return [
        {"file": s.traceback[0].filename, "line": s.traceback[0].lineno,
         "size_kb": round(s.size / 1024, 1), "count": s.count}
        for s in stats
    ]
```
Commands: `curl -s 127.0.0.1:8040/debug/memory` (turns tracking on), traffic
`python loadgen.py --scenario thumbnails --duration 20 -c 5`, then
`curl -s '127.0.0.1:8040/debug/memory?top_n=5' | python -m json.tool`.
Look for `app/images.py` — the `getvalue()` line in `get_thumbnail` (where the
memory block holding the bytes is typically allocated or last resized), not
the line with the assignment to the cache. If it is not in the top 5, ask for
more rows (for example `top_n=20`).
Full solution: `solutions/ex07_profiling.py`.
