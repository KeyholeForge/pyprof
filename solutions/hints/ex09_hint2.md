# ex09 — hint 2: Które API/narzędzie

- Test „to samo żądanie × N”: `curl -s -o /dev/null "127.0.0.1:8040/images/$ID/pipeline/szkic?n=[1-2000]"`
  (2000 identycznych żądań), potem `ps -o rss= -p $PID` i `curl -s 127.0.0.1:8040/debug/objects`.
- Kto zaalokował: `PIXELFORGE_TRACEMALLOC=1` + `/debug/memory`, albo
  `memray run … ` i `memray flamegraph --leaks`.
- Kto trzyma: `gc.get_objects()` (filtruj po `type(o) is pipeline.FilterPipeline`) i
  `gc.get_referrers(obiekt)` — idź w górę, aż trafisz na słownik modułu `app.pipeline`.
- Naprawa: albo jeden współdzielony graf na preset (`_PIPELINES`, `_get_pipeline`),
  albo `try/finally` z `pipe.close()` (→ `EVENTS.unsubscribe`).
