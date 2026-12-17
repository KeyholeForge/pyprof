# ex07 — hint 1: Direction

`tracemalloc` is a stdlib module — you do not install anything extra.
You have to START it (`start()`) before it can show anything, and
then take a `snapshot()` to ask about the state. So the first request to
`/debug/memory` on a fresh process may return an empty list (and a `note`) —
that means it has just turned tracking on. Generate traffic and ask again.
