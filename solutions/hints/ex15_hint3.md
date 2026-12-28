# ex15 — hint 3: Pseudocode / ready-made command

```python
# app/main.py, lifespan:
profiling.init_profiling(
    app_name=config.PYROSCOPE_APPLICATION_NAME,
    server_address=config.PYROSCOPE_SERVER_ADDRESS,
    tags={"service": "pixelforge", "version": "v2-fixed"},  # first run; "v1-regressed" after reverting the sepia fix
    wall=config.PYROSCOPE_WALL,
)
```

Before each run: stop the application, `python scripts/reset_uploads.py`,
`PYROSCOPE_WALL=0 uvicorn app.main:app --host 127.0.0.1 --port 8040`, then the
same loadgen command.

The difference in function shares between versions — the script from step 8 of the
exercise: `python profiles/compare_versions.py v2-fixed v1-regressed 40`.
If you repeated a run, replace the first two arguments with the same `version`
values you use in the UI, in before/after order.
Write the result of the comparison in `profiles/ex15_comparison.md`, starting
with the pair you compared (if you repeated a run, the new values):

```
Before version: v2-fixed
After version: v1-regressed
```

Write these two lines exactly in this form: plain text at the start of a line,
the bare value without quotes and without a full stop at the end. If you
repeated a run, replace the values in these lines instead of adding a second
line with the same key.
