# ex11 — hint 1: Direction

The profiler mode (cpu or wall) is chosen **once, at process startup** —
calling `pyroscope.configure()` again while the agent is running is refused
(it returns `False`) and changes nothing (verified on `pyroscope-io` 1.4.0). That is why `init_profiling` gets
a `wall` parameter, and you switch the mode with a **restart** with `PYROSCOPE_WALL=1`.

Separately: flaw F6 is a temporary, blocking `time.sleep(2)` in an `async def`
function in `app/main.py`. Measure its effect with the response time of the
trivial `/health` run in parallel.
