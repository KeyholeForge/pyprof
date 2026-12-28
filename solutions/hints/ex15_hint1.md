# ex15 — hint 1: Direction

Add the `version` key to the `tags` dictionary passed to `init_profiling` in
`app/main.py` (`lifespan`). Change the value between successive, **separate**
runs of the application (restart!): a repeated `configure()` in a running process
is refused, so the static tags do not change. Before each run stop the
application and clear the uploads. Between the runs, revert/restore one fix
(sepia). Every run you want to see separately needs its own value: runs with the
same value add up in one query. Record the pair you compare in your notes on two
lines: `Before version: …` and `After version: …` (the checker reads them).
