# ex09 — hint 3: Pseudokod / gotowa komenda

Naprawa A (główna), `app/images.py`:

```python
import threading
_PIPELINES: dict[str, pipeline.FilterPipeline] = {}
_PIPELINES_LOCK = threading.Lock()

def _get_pipeline(preset):
    pipe = _PIPELINES.get(preset)
    if pipe is None:
        with _PIPELINES_LOCK:
            pipe = _PIPELINES.get(preset)
            if pipe is None:
                pipe = _PIPELINES[preset] = pipeline.FilterPipeline(preset)
    return pipe

# w apply_pipeline: pipe = _get_pipeline(preset)   # zamiast pipeline.FilterPipeline(preset)
```

Naprawa B (lokalna): `pipe = pipeline.FilterPipeline(preset)`, potem
`try: … finally: pipe.close()`.

Pełny kod i wariant `WeakMethod`: `solutions/pipeline_fragmenty.py`.
Dowód: `curl -s 127.0.0.1:8040/debug/objects` po 2000 żądaniach — `live_pipelines` ma być
1 (A, żądany jeden preset) lub 0 (B), nie 2000. Notatki do `profiles/ex09_notes.md` muszą zawierać
`get_referrers` i `EVENTS` (min. 200 znaków). `python check.py ex09` uruchamia po 30
identycznych żądań na preset (i 30 zakończonych błędem) i liczy żywe grafy.
