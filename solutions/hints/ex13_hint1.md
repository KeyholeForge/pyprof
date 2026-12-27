# ex13 — hint 1: Direction

Instead of the loop `for url in urls: await fetch_one(...)`, run all the fetches
**at once** with `asyncio.gather` and wait for the full set of results with a
single `await`. You will not see the flaw as a wide frame in the profile (a
suspended coroutine is not on any thread's stack) — you prove it with the
**time** of the batch and the order of events from the `trace` hook.
