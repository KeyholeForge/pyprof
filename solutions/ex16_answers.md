# solutions/ex16_answers.md — answer key for the final challenge

Open THIS file only AFTER you have written down your own diagnosis in
`profiles/ex16_diagnosis.md` (exercise 16, step 8). Below are the four flaws
restored at once (F1, F2, F3, F6-occasional), each in the pattern: **symptom →
evidence → cause → fix** — with numbers from the COMBINED measurement (macOS, Python 3.14,
`pyroscope-io` 1.4.0, origin with a 25 ms delay; your numbers will differ —
compare orders of magnitude and patterns, not values).

## The big picture (phase A: `--scenario final`, 90 s, c=8, wall mode)

| | flaws (F1 F2 F3 F6) | everything fixed |
|---|---|---|
| requests in 90 s | about 4,400–5,100 (in my run 5,065) | about 45,400 |
| latency p50 / p95 / max | 5.9 ms / **843 ms** / 2.6 s | 5.5 ms / 57.5 ms / — |
| nginx: connections / requests | **3,587 / 3,587** | 885 / 31,149 |
| RSS after the run | 240–270 MB | 317 MB |

(The "fixed" column — a measurement from the course preparation, a different session,
the same scenario and duration; the breakdown of requests in the "flaws" column: filters
753, fetch 1,269, thumbnails 2,075, upload 732, reports 236 requests. The `/health`
sensor values are not given here: the sensor in step 5 has changed since my run. The
fixed application ended with a higher RSS, after about ×9 more requests: a single RSS
reading after a run does not show a leak — growth between the phase B series does.)
Throughput grows about ×9 after fixing everything. It is the combined effect of the
flaws: removing F2 or F6 alone gave only ×1.3–1.5 in the isolation test below.

---

## Flaw 1: F2 — naive CPU filter (sepia)

- **Symptom:** a latency tail — p95 ≈ 0.84 s with a median ≈ 6 ms (loadgen gives one
  distribution for all requests, so the tail alone does not say which requests form it).
- **Evidence:** Pyroscope, `endpoint=filter`: in **wall** mode the function `_sepia_naive`
  has about **83%** of own samples, in **cpu** mode about **99%** (`GaussianBlur.filter` about
  7% in wall). It is visible in both modes, because it is work on the processor (`filter`
  is a `def` endpoint, it runs in a pool thread, so the tag is reliable). A conclusion
  without reading the code: a function with a double loop over pixels.
- **Cause:** `_sepia_naive` computes sepia pixel by pixel in pure Python
  (millions of interpreter iterations) instead of a vectorized Pillow operation.
- **Fix:** `img.convert("RGB", matrix=SEPIA_MATRIX)` — `solutions/filters_snippets.py`
  (exercise 5). Sepia 730 ms → 15 ms (about ×49) on the largest image.
- **Pitfall:** a pure-Python loop holds the GIL, so the threads computing sepia can also
  delay `GET /health` (see the "isolation test" below) — in my run, without F6 (F1, F2
  and F3 restored), the `/health` tail was about as large as in the final.

## Flaw 2: F6 — occasional event loop blocking in an async handler

- **Symptom:** in a healthy application `/health` answers in ms; here it is delayed in
  jumps (with F6 and without F2 there was still a tail, see the isolation test), and
  throughput drops by about ¼ (in 45 s: 2,503 instead of 3,323 requests without F6).
- **Evidence:** Pyroscope, **wall mode**, `endpoint=fetch`: the frame **`fetch_image`**
  has about **36%** of *own* samples (self) — `time.sleep` itself has no separate frame,
  because it is a C function, so the time is counted in the function that called it. In
  **cpu mode** this frame has **no visible own time** (self) — at most it appears as the
  parent of other frames: the thread slept, it did not compute. This
  *wall ↔ cpu* difference is the deciding signal — not the look of `/health`. Pitfall:
  the `endpoint=fetch` tag in an `async def` is per event loop thread, so next to
  `fetch_image` you see `KqueueSelector.select` (about 19%; `EpollSelector.select` on
  Linux), `_path_stat`,
  `create_default_context` (other frames), and the profile of the whole service is
  dominated by `Condition.wait` (about 71%).
- **Cause:** `time.sleep(0.3)` in about 10% of `fetch_image` calls (`async def`) —
  it blocks the event loop thread, so *all* concurrent requests wait.
- **Fix:** remove the block; when you need a delay — `await asyncio.sleep(...)`, when
  you need to call a blocking API — `await asyncio.to_thread(...)` (exercise 11).

## Flaw 3: F3 — a new TCP client per request + sequential fan-out

- **Symptom:** `POST /images/fetch` and especially `fetch-batch` are slow relative to the
  network to `origin`; almost nothing in the cpu profile.
- **Evidence (order of readings):** (1) **`nginx_status`: the increase in `accepts` = the
  increase in `requests`** (in my run 3,587 / 3,587: every request is a new connection;
  the counter also includes Docker's healthcheck and your own readings, each of them one
  connection with one request), versus 885 / 31,149 after the fix; (2) the **wall**
  profile: `create_default_context` about **11%** of the samples of `endpoint=fetch` and
  about **14%** of `fetch-batch` — building the HTTP client (an SSL context) on every
  request; in cpu the trace is negligible (< 1–3%): loading the CA certificates runs in
  C with the GIL released, and cpu mode samples only threads holding the GIL; (3) an
  optional, separate timing check, as in exercises 12–13 (loadgen in phase A does not
  time single fetches): there a single fetch took about 70 ms instead of about 31 ms,
  and a batch of 8 URLs about 0.9 s instead of about 45 ms (in exercise 13, with the
  shared client, the `trace` hook showed requests starting one after another, every
  ~30 ms, instead of all at once). Do not look for "a long flat stretch in I/O": a
  request suspended on an `await` is on no thread's stack, so the profile shows at most
  the event loop waiting in its selector, not which request is waiting.
- **Cause:** `app/fetch.py` creates `async with httpx.AsyncClient() as client:` on EVERY
  `fetch_one` (a new TCP connection, a new SSLContext) AND `fetch_batch` downloads the
  URLs in a `for` loop instead of in parallel.
- **Fix:** a shared `httpx.AsyncClient` in `app.state` (exercise 12) and
  `asyncio.gather` in `fetch_batch` (exercise 13) — `solutions/fetch_snippets.py`.

## Flaw 4: F1 — an unbounded thumbnail cache (a growing cache)

> A note on F1b (exercise 9). The restored files from `main` also contain the real
> leak F1b (a pipeline built per request), but **it is not part of the final**: the
> `final` scenario does not call `/pipeline`, and adding it would not give a
> distinguishable signal. Measurement: 2000 pipeline requests ≈ +65 MB RSS (≈ 32 KB per
> request), so with a share of a few percent of the roughly 4.4–5.1 thousand requests of
> phase A it would be less than 10 MB against an RSS of 240–270 MB (the same reason F1 is
> invisible in phase A). In memory phase B, F1 (thumbnails) remains, because it has a
> clear, separate signal, and you practice F1b in full in exercise 9.

- **Symptom:** in phase A (mixed traffic) **practically invisible** — 2,075 thumbnails in
  90 s is about 15 MB in the cache, against an RSS of 240–270 MB for the whole process.
  Only **phase B** (separate `thumbnails` traffic, a large key space) shows
  growth: RSS **66 → 364 → 510 → 653 MB** after each successive 20 s (after the fix,
  after each 20 s: about 237 → 226 → 221 MB, a plateau). The sign of the flaw is the
  growth from series to series, not the jump after the first series.
- **Evidence:** (1) `ps`/RSS grows monotonically in phase B; (2) `tracemalloc`
  (`PIXELFORGE_TRACEMALLOC=1`, `GET /debug/memory`): the line
  **`app/images.py:91`** (`data = buf.getvalue()` in `get_thumbnail`) — `count`
  grows 16.9 k → 34 k → 51.6 k (after the fix about 200); (3) memray `--leaks`, in a
  separate run: `images.py:91 get_thumbnail` about 113 MB (a different run than the RSS
  series, so do not compare the two numbers). This is the **allocation site**, not the
  assignment to the dictionary — tracemalloc shows where the bytes were created.
- **Cause:** `THUMBNAIL_CACHE` is a plain `dict` with no limit — every new
  `(image_id, size)` pair adds an entry that nothing removes. It is an *unbounded cache*
  (grows with the number of unique keys; each loadgen run uploads a new pool of 100
  images, so every series brings new keys), not a leak from a lost reference.
- **Fix:** a cache with LRU eviction (`OrderedDict`, limit 200) —
  `solutions/images_snippets.py` (exercise 8).

---

## Isolation test: where does the `/health` tail come from?

The `/health` tail here has **more than one possible cause** — that is the lesson of
this final: do not attribute a symptom to one flaw without an isolation attempt. The
same traffic (`final`, 45 s, c=8, wall), one run per state:

| state | requests in 45 s | `/health` tail compared with the final (my run) |
|---|---|---|
| F1 + F2 + F3, **without F6** | 3,323 | about as large |
| F1 + F3 + **F6**, without F2 | 3,738 | smaller, but still there |
| F1 + F2 + F3 + F6 (final) | 2,503 | (reference) |

Without F2 a smaller tail is still there, so F2 is not its only cause; F6 blocks the
event loop for 0.3 s at a time (the flaw from exercise 11), which delays every
request, `/health` included. Without F6 the tail is about as large as in the final,
so in this run its size comes from F2, and one run per state cannot show whether F6
adds anything on top. The tail alone does not tell you which flaw is present; the
profiles settle it: F2 is visible in cpu and wall (`endpoint=filter`), F6 only in wall
(`endpoint=fetch`, `fetch_image`). (The `/health` values are not given: the sensor in
step 5 has changed since my run. To repeat the test, run phase A for 45 s with the
sensor limited to 45 s (`SECONDS + 45`) twice: once with all four flaws (the
reference) and once with one flaw removed — e.g. the two F6 lines from step 3 —
restarting the application before each run.)

---

## Self-assessment rubric

Fill it in AFTER you finish the diagnosis — copy it to `profiles/ex16_rubric.md` and fill
it in there (outside git, see exercise 16, step 11):

1. **Source of the diagnosis** — for each of the 4 flaws: did you reach the hypothesis
   through a tool (wall/cpu profile, `nginx_status`, `/health`, RSS), or did you at some
   point look into the `app/` code BEFORE forming a hypothesis? Be honest — this is not a
   test.
2. **Tool choice** — for each flaw: did you know right away whether to reach for a
   profile (blocking on a thread) or for a stopwatch/counter (waiting on an `await`)?
3. **Number of hypotheses** — how many did you form and reject BEFORE hitting the cause,
   per flaw? (0 = you got it on the first try)
4. **Isolation** — did you attribute any symptom (e.g. the `/health` tail) to one flaw
   when it turned out to have more than one possible cause? How did you separate them (or
   how would you separate them)?
5. **What you would do first next time** — which diagnostic step would you perform FIRST
   in the same incident (e.g. "I would compare wall with cpu right away")?
6. **A flaw invisible in one phase** — F1 was not visible in phase A. What would have
   happened if you had concluded "memory is fine" after phase A alone?
