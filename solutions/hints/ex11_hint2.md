# ex11 — hint 2: Which API/tool

In `init_profiling` replace the constants `oncpu=True, gil_only=True` with
expressions that depend on `wall`: `oncpu=not wall`, `gil_only=not wall`.
`gil_only=False` is needed because threads that are sleeping, waiting or
standing in `fsync` **do not hold the GIL** — with `gil_only=True` they would
be cut out of the profile. Add `mode` (`"wall"` or `"cpu"`) to the tags so you
can tell the two runs apart in Pyroscope. Also save `wall=wall` in `_STATE`,
so that `status()` and `GET /health` report wall mode.

Starting: `PYROSCOPE_WALL=1 uvicorn app.main:app --host 127.0.0.1 --port 8040`.
Verification: `curl -s 127.0.0.1:8040/health` → `"mode":"wall"`.

In the UI choose the `process_cpu` profile type (wall is under that name too —
the `mode` tag tells it apart) and filter by `endpoint`. In wall mode do not
look at the profile of the whole service: a large part of the samples can be
taken by idle threads (`Condition.wait`).
