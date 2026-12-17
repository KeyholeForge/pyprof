# ex07 — hint 2: Which API/tool

`tracemalloc.is_tracing()` checks whether it is already running. `tracemalloc.take_snapshot().statistics("lineno")`
returns a list sorted by size in descending order — every element has `.size`,
`.count` and `.traceback[0]` (file + line of the allocation site: by default
tracemalloc stores only the most recent frame).
