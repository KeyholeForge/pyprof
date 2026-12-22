# ex09 — hint 3: Pseudocode / ready-made command

Fix A (the main one), `app/images.py`:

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

# in apply_pipeline: pipe = _get_pipeline(preset)   # instead of pipeline.FilterPipeline(preset)
```

Fix B (local): `pipe = pipeline.FilterPipeline(preset)`, then
`try: … finally: pipe.close()`.

Full code and the `WeakMethod` variant: `solutions/pipeline_snippets.py`.
Proof: `curl -s 127.0.0.1:8040/debug/objects` after 2000 requests — `live_pipelines` should be
1 (A, one preset requested) or 0 (B), not 2000. The notes in `profiles/ex09_notes.md` must contain
`get_referrers` and `EVENTS` (at least 200 characters). `python check.py ex09` runs 30
identical requests per preset (and 30 failing ones) and counts the live graphs.
