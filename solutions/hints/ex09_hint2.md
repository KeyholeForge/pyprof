# ex09 — hint 2: Which API/tool

- The "same request × N" test: `curl -s -o /dev/null "127.0.0.1:8040/images/$ID/pipeline/sketch?n=[1-2000]"`
  (2000 identical requests), then `ps -o rss= -p $PID` and `curl -s 127.0.0.1:8040/debug/objects`.
- Who allocated: `PIXELFORGE_TRACEMALLOC=1` + `/debug/memory`, or
  `memray run … ` and `memray flamegraph --leaks`.
- Who holds: `gc.get_objects()` (filter by `type(o) is pipeline.FilterPipeline`) and
  `gc.get_referrers(obj)` — go upwards until you hit the `app.pipeline` module dict.
- Fix: either one shared graph per preset (`_PIPELINES`, `_get_pipeline`),
  or `try/finally` with `pipe.close()` (→ `EVENTS.unsubscribe`).
