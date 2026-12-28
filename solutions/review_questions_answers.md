# solutions/review_questions_answers.md — answer key to the review questions

Look here AFTER your own attempt at answering the review questions of each
exercise (`exercises/01.md` … `16.md`).

## Exercise 1 — Setup and the first flame graph

1. The width of a frame = the share of samples (in the selected time window)
   in which the function appears at this point in the stack, including the
   functions it calls — not its duration and not the number of calls. A
   function called once that runs for a long time can have a narrower frame
   than a function called thousands of times for a short time, if the latter
   consumes more samples in total. In the course's CPU mode (`gil_only=True`)
   only threads holding the GIL are sampled, so it is a share of those
   samples, not of the whole CPU time of the process.
2. Because `pyroscope.configure()` starts the SDK client (among other things,
   the thread that collects samples and sends them to the server) — samples
   from before the configuration are simply not collected; there is no
   "backfilling" of a profile. Calling it at startup means the profile covers
   the traffic from the first request. For the same reason you choose the
   profiler mode (cpu/wall) at startup: calling `configure()` again while the
   agent is already running is refused (on `pyroscope-io` 1.4.0 it returns
   `False`, and the mode and tags stay the same).
3. The profile will be very "grainy" — at 1 Hz the profiler targets one
   sampling opportunity per second on average, so short requests (5 ms) are
   easily missed; with little traffic the shares are noisy and short code
   paths may be missing altogether. With more observations under a comparable
   workload, random noise may decrease — you just need far more of them.

## Exercise 2 — py-spy

1. `top` is a LIVE view, refreshed periodically, aggregating samples over time
   (like the system `top`); `dump` is a ONE-OFF snapshot of the stack of all
   Python threads at one exact moment.
2. `tracemalloc` works INSIDE its own process (Python instruments itself) — it
   does not need access to the memory of ANOTHER process. `py-spy` reads the
   memory of SOMEONE ELSE's process from the outside, and macOS allows that
   only to root (or a signed debugger) — hence `sudo`. SIP is a separate,
   additional block: even root cannot read SIP-protected binaries such as
   `/usr/bin/python3`. On Linux attaching by PID usually needs root as well,
   unless the system's ptrace policy and your permissions allow it (e.g.
   `CAP_SYS_PTRACE`, or `kernel.yama.ptrace_scope` set to 0). In a Linux
   container started with `--cap-add SYS_PTRACE`, py-spy works without
   `sudo` on processes of the same container.
3. In the filter phase loadgen draws `grayscale`, `blur` and `sepia` with equal
   odds for every request, so only about 1/3 of the draws are sepia (the image
   uploads before that phase are not filters). In this snapshot 3 of the 5
   busy worker threads had a `_sepia_naive` frame. That is consistent with the
   hypothesis that a sepia request holds a worker thread longer than the other
   filters, but it does not prove it: one snapshot is a single sample. Take a
   few more dumps during the traffic to see whether the pattern repeats;
   `py-spy top`, which skips idle threads by default, answers a different
   question (where the samples of the running code fall), not how many threads
   are busy. The snapshot does not tell you how much CPU sepia uses either —
   in CPython with the GIL only one of those threads can execute Python code at
   a time (a thread shown as `idle` may, for example, be waiting for the GIL),
   so they take turns rather than compute in parallel — and it gives you no
   request latencies or thread holding times; measure those separately.

## Exercise 3 — cProfile + snakeviz

1. cProfile records supported call events — the calls and returns of Python
   functions and of selected built-ins such as `min` (instrumentation) — and
   that bookkeeping costs time on
   every recorded call — the more tiny calls (like the 9 million `min` calls in
   the pixel loop), the bigger the overhead. It does not fall evenly on all
   functions, so even the proportions can get skewed. A sampling profiler only looks
   at the stack from time to time, so its overhead is usually much lower. The
   overhead matters whenever you read the timings rather than the call counts,
   and when profiling code in production under real load — there you rather use
   a sampling profiler (py-spy/Pyroscope); the time of a single function is
   benchmarked offline with `timeit`.
   Numbers from my run: the same image took about 0.7 s per call under the
   `timeit` command from exercise 6 and about 1.5 s under cProfile — a rough
   comparison, not a controlled measurement of the overhead.
2. `tottime(A)` is about 10% of `A`'s time (only the body of `A`, excluding
   `B`); `cumtime(A)` is 100% of `A`'s time (`A`'s own time plus the time in
   `B`). Measured against the whole profile, both numbers also depend on what
   else runs outside `A`.
3. Because the script enables the profiler only around the call to
   `_sepia_naive`: opening and decoding the JPEG and the RGB conversion happen
   before `enable()`, and there is no FastAPI/Starlette/HTTP layer (request
   parsing, middleware), no JPEG encoding of the response and no saving at all.
   In exercise 1, Pyroscope samples eligible stacks in the running service
   (CPU mode, GIL-holding threads), not just this function, so frames from
   that path (request handling, encoding the result, middleware) can appear in
   its flame graph when samples land in them — as a share of samples, not as a
   timing breakdown of a single request.

## Exercise 4 — Tagging and reading flame graphs

1. Different keys add up (a sample has both tags). The same key with a
   different value: in my first run (pyroscope-io 1.4.0; 3 × 4 s of CPU work,
   outer `k=outer`, inner `k=inner`) all ≈12.5 s of CPU went to `k=outer`, and
   `k=inner` got 0. Repeated runs did not give a stable winner: with the same
   nesting, ≈12 s landed on `k=inner` and 0 on `k=outer` (twice); in a variant
   with extra work outside the inner block, the samples went all to `k=outer`
   (once) or were split between the two values (twice). Which value a sample
   ends up under is undefined.
   The mechanism in the SDK: pyroscope-io 1.4.0 does not keep a stack of
   values. Entering a block adds a (thread, key, value) tag and leaving it
   removes that same tag, so inside the inner block the thread carries both
   `k=outer` and `k=inner` at once; nothing masks the outer value. Which of
   the two the stored profile ends up showing is what the runs above could
   not pin down.
   Conclusion: do not nest the same key; to distinguish layers, use different
   keys.
2. For a single frame, read its tooltip: **self** is the weight of samples
   ending at that frame (the function was executing its own code); **total**
   is the weight of samples passing through it, including its callees. On the
   flame graph, self is the part of the frame's width not covered by its
   children (the frames directly below it in Pyroscope). A large self means
   that a large share of the sampled CPU in this view was spent directly in the
   function's own code (one long call or many short ones — the profile does not
   say which), not that each call is slow; a large total with a small self
   means its children cover almost all of its width, so the cost lies deeper.
   The table groups the results by function, so for a function that appears in
   several places in the stack its row can differ from a single frame. The
   height of a frame is only a level of the stack, not a measure of cost.
3. Because one process serving many different routes mixes the costs of
   completely different operations in one profile — without tagging you cannot
   tell "this endpoint takes most of the CPU" from "another endpoint dominates
   the profile and hides the first one" on a shared, undivided flame graph.
   Tags split the profile by route; they show how the sampled CPU is
   distributed, not the latency of each request.
   Caveat: the tag is set per thread, so for `async def` endpoints (a shared
   event loop thread) the tags of concurrent requests get mixed — for `def`
   (a synchronous handler runs on a pool worker thread for its whole
   execution) they are reliable (exercise 11).

**Mini-incident (step 6) — what to expect.** Read this only after you have
written down your hypothesis. In my run, the CPU profile under
`endpoint=upload` showed `save_bytes` with about 11% of the self samples and
the multipart parser wider next to it (about 20%). These are observations from
my environment, not numbers you must reproduce, and not a like-for-like
comparison: one is the self share of a single function, the other the width
of a frame that includes its callees, and the parser share under the tag is
only approximate (step 6). To judge how much of the sampled CPU the
file-saving path accounts for, read its Total, including callees, in the
unfiltered `pixelforge` profile for the upload-only window. If that Total is
small, the CPU profile allows you to say that the CPU cost of the upload path
does not lie mainly in the file-saving code. What it cannot show:
`save_bytes` calls `os.fsync` after every chunk, and while the disk completes
the write the thread waits off the CPU — the profiler in CPU mode
(`oncpu=True`, `gil_only=True`) takes no samples of that waiting. CPU sampling
does not tell you how long the thread was blocked on `fsync` or whether that
wait caused the reported slowness; that needs a different measurement —
wall-clock mode in exercise 11 (in my run the same `save_bytes` had 59% there,
a share of wall-clock samples that cannot be compared 1:1 with shares from CPU
mode) and the disk exercise 14.

## Exercise 5 — Fixing the naive sepia filter

1. The Pillow matrix operation runs the per-pixel loop in native code (C),
   without the Python interpreter's per-pixel overhead (bytecode, indexing
   through the pixel-access object, creating tuples and numbers, type
   checks) — the same coefficients, much less "wrapping" around them. Both
   versions are still O(pixels). The results are not bit-for-bit identical:
   Pillow rounds each channel to the nearest integer and clips it to 0–255 in
   the same operation, while the loop truncates with `int` and caps with
   `min(255, …)`, so a channel value may differ by 1 level.
2. It would reduce the SYMPTOM (fewer pixels = fewer iterations = faster), but
   it would NOT fix the CAUSE (the algorithm would still be O(pixels) in pure
   Python) — for the original image size the problem would come back. It would
   also change the result (a smaller image), so it is not a fix at all.
3. If the grayscale requests spent more sampled CPU (holding the GIL),
   `filter=grayscale` could have the largest root Total in the
   `endpoint=filter` view. Sort the table by Self in the `filter=grayscale`
   view to see where that weight goes — for example its own Python loop or an
   inefficient color conversion called from the `grayscale` branch of
   `apply_filter`; the function with the largest Self for the whole endpoint
   need not come from that filter. A slow request alone does not tell you
   either ranking, and you should not assume up front that all filters have
   the same class of flaw. If the slow part were native code that releases
   the GIL, this CPU profile (`gil_only=True`) could barely show it — measure
   the request timings (step 3) and use a wall-clock profile (exercise 11)
   instead.

## Exercise 6 — Microbenchmarks

1. With automatic cyclic GC on, a collection can start during the timed loop
   and its work then counts towards the time; switching it off makes runs more
   comparable. But a collection is triggered by net allocations of container
   objects — often the measured code's own — so its work can be part of the
   real cost (`04a-cpu-internals.md`, "Microbenchmark pitfalls"). With GC off,
   code that creates many container objects that stay alive or form reference
   cycles can look faster than it will be in the application. Reference
   counting still runs: short-lived objects without cycles are freed
   immediately either way. If that cost belongs to what you measure, switch the
   GC on in the setup (`-s "import gc; gc.enable()"` together with the rest of
   your setup) and note that choice.
2. A microbenchmark times ONLY the call of one function on an already decoded
   image. The request time from exercise 5 (step 3) also includes the upload
   lookup, JPEG decoding, the RGB conversion, JPEG encoding, writing the result
   file (with `fsync` after every chunk, F4), HTTP, and under load also queueing
   and contention for the GIL, connections and the disk. The Pyroscope CPU
   profile does not measure elapsed request time: with
   `oncpu=True, gil_only=True` it estimates where CPU time is spent from
   samples of threads holding the GIL. It does not measure waiting time and
   misses native work while Pillow has released the GIL. Three different
   views, three different numbers; none of them replaces the others.
3. No. In your microbenchmark the accumulator is a local variable of the
   function that `timeit` builds, so CPython can often extend the string in
   place without copying the text built so far (an optimization, not a
   language guarantee — `04a-cpu-internals.md`). That does not guarantee a
   cost per line independent of the length of the result: an append can
   still copy the whole prefix, for example when the buffer has to move or
   when the appended line needs a wider Unicode representation. If every append
   copies the growing prefix — for example when a second reference to the
   string being built exists (exercise 9, ★ Bonus B, `concat_keep`), when the
   accumulator is a global variable or an attribute, or when you concatenate
   `bytes` — then with lines of similar length the total copying work is
   quadratic in the number of lines. The ratio of the two versions need not
   grow between 500 and 100,000 lines; compare the two cases using your
   measurements. Whether
   a difference matters is decided by its absolute value next to the rest of
   the work in the request (in exercise 9 every report row also opens an image
   file), not by the ratio: look at the absolute difference you wrote down for
   500 lines (µs) and for 100,000 lines (ms).

## Exercise 7 — tracemalloc

1. `tracemalloc` records ONLY blocks allocated (or resized) AFTER `start()`
   was called. Starting it does not go back and record blocks that already
   exist (e.g. from imported modules): they have no recorded origin, so
   `take_snapshot()` does not include them — unless such a block is resized
   through a traced allocator after `start()`; then it can appear at the line
   of the resize.
2. The first call on a fresh process shows nothing (`top_allocations: []`
   and a `note`): the call itself turns tracing on, and nothing was recorded
   before it (`take_snapshot()` alone would raise an error while tracing is
   off; the empty list is what your implementation returns, and the endpoint
   wraps it in `top_allocations` and adds a `note`). If
   `PIXELFORGE_TRACEMALLOC=1` started tracing in `lifespan` (after the
   application's modules were imported), the first snapshot can already show
   live traced blocks allocated afterward, including allocations made during
   later imports. Enabling tracing does not retroactively record earlier
   allocations (except a block resized later, see answer 1). To track the
   imports before `lifespan`, enable tracing at interpreter startup
   (`PYTHONTRACEMALLOC=1` or `python -X tracemalloc`).
3. It would show the net CHANGE per line between two moments (`size_diff`,
   `count_diff`, positive or negative) instead of everything still alive.
   That makes something that keeps growing easier to spot, because lines
   that stay constant (startup, one-time allocations) get a difference near
   zero. A difference of zero does not mean that nothing was allocated or
   freed in between — only that the net change is zero.
4. From a single result you cannot tell. A snapshot shows the traced blocks
   alive at that moment, grouped by allocation line; one reading does not
   distinguish a buffer of a request still in progress from a block kept for
   good. If two readings taken after the traffic has finished show the
   line's `size_kb` and `count` going up, blocks from this line outlive the
   requests that allocated them, so something keeps references to them. Who
   holds them, you read from the code: `THUMBNAIL_CACHE[cache_key] = data` in
   `get_thumbnail` keeps every generated thumbnail, and the cache has no
   limit (flaw F1, exercise 8). `count` is the number of traced blocks from
   this line, not the number of cache entries (`len(THUMBNAIL_CACHE)`).

## Exercise 8 — memray and an unbounded cache

1. Without the flag, the memray flame graph shows the traced allocations
   alive at the moment of peak traced memory during the capture (memray's
   high-water mark); allocations freed before that moment are not in it.
   `--leaks` shows the traced allocations made during the capture and still
   not freed when it ended. Neither shows a trend: in a leaks report a cache,
   a true leak, imported modules and memory the allocator keeps for reuse
   look the same — you tell them apart by what the frame is, by reading the
   code and by measuring again under controlled traffic.
2. FIFO evicts by ORDER OF INSERTION, regardless of whether an entry is used
   often; LRU evicts by LAST USE. The difference matters when some thumbnails
   are requested much more often than others (e.g. a popular image at 128 px)
   — LRU keeps the "hot" entries, FIFO might evict them despite frequent use.
   loadgen draws uniformly, so no key has a higher request probability
   within a burst — there are no hot thumbnails; this exercise does not
   compare the hit rates of LRU and FIFO. The limit of 200 is there to bound
   the number of entries, not to make the cache effective.
3. You gain a thread-safe LRU in one line, with hit/miss statistics
   (`get_thumbnail.cache_info()`); `get_thumbnail(image_id: str, size: int)`
   has hashable arguments, so the key `(image_id, size)` works. You lose
   direct access: there is no `THUMBNAIL_CACHE` to inspect (no
   `len(THUMBNAIL_CACHE)` for the Bonus) and no way to drop a single entry —
   only `cache_clear()` for all of them. The key is exactly the call
   arguments, so if the function ever got an unhashable argument, or
   arguments that mean the same thumbnail but compare differently, the
   decorator would no longer fit. Simultaneous misses for the same key can
   compute the thumbnail twice, just like with the hand-written version (its
   lock guards only the cache operations). Both bound the number of entries,
   not their bytes. The decorator replaces `THUMBNAIL_CACHE`: remove the dict
   from the function body, otherwise it keeps growing underneath. For the
   Bonus, read `get_thumbnail.cache_info().currsize` instead.
4. Not necessarily. RSS measures the whole process's resident memory. After
   the fix, the process can still hold entries up to the limit, the rest of
   its memory (imports, buffers used while decoding images) and memory that
   the allocators keep for reuse instead of returning it to the system, so
   RSS may stay above its starting value after a valid fix. You decide with
   separate checks. The number of entries stays within the limit
   (`python check.py ex08`, or the Bonus field in the running application) —
   that is the check of the fix itself. Under the same generator settings,
   record whether RSS levels off and whether the visible `size_kb` and
   `count` of the allocation line still change between readings, and note
   missing rows separately; none of these readings proves the entry limit.
5. Both can appear as growing RSS, but a cache grows with *new keys* (the number of
   entries follows the distinct keys), while a true leak grows with *the
   amount of work*, identical requests included. The experiment: in
   completed batches, repeat one existing request (one image ID at one size)
   many times and, separately, send requests with new keys; after each batch
   read the number of entries (the Bonus field) and the live objects, traced
   blocks or outstanding native allocations. For this cache the repeats add
   no entries and new keys do
   (before the fix). If the number of live objects keeps rising after each
   completed batch of identical work, with nothing queued, investigate a
   leak. It is a clue, not a verdict on its own (`06a-cpython-memory.md`):
   identical requests can also feed a backlog (watch the queue length during
   and after traffic), and a leak can sit on a path
   your requests never take. Our F1 is a cache without a limit; the true
   leak (F1b) is in exercise 9.

## Exercise 9 — A true memory leak (F1b)

1. Repeat **the same** request many times, one batch after another, and
   watch RSS and the number of live objects. For a cache, repeated keys add
   nothing after the first hit (the thumbnail: one key, one entry); for a
   leak, the number of live objects grows with the number of requests (the
   pipeline: `live_pipelines` higher by 2000 after every series of 2000
   requests). What shows it: the instance count is higher after each
   completed series of identical requests, with nothing queued (for the
   cache, repeated keys add nothing); RSS flat vs linear is consistent with
   that, but RSS alone does not tell a cache, a leak and a backlog apart.
2. Both tell you **who allocated**. tracemalloc's "top" view groups by the
   deepest frame (here the line in `PIL/Image.py`, in `tobytes`; line 895 in
   Pillow 13.0.0); memray keeps the whole stack, so above that same leaf it
   shows `apply_pipeline` → `FilterPipeline.run` → `node.last_output =
   img.tobytes()`. Pillow allocated the bytes, but on the command of our
   line. Neither tells you **who holds** them — that is `gc.get_referrers`.
3. `FilterPipeline` ← bound method `on_progress` ← list of subscribers ←
   `EventBus` (`EVENTS`) ← the `app.pipeline` module dict. Fix A removes the
   link "a new graph on every request, registering itself on the bus" (there
   is one graph, and the list does not grow). Fix B breaks the link "the list
   holds the method" (`EVENTS.unsubscribe` in `finally`); a graph is still
   built on every request.
4. Because `EVENTS.publish` calls every subscriber, and the leak leaves more
   and more of them: each live graph adds one call to every broadcast, so the
   cost of one broadcast (`publish_us`) grows linearly with the number of
   subscribers. Every request publishes 3 events (one per node), so the
   requests slow down together with it — compare the series times before and
   after the fix.
5. When the graph has to be built per request (request state lives in the
   object) and must not be shared. `WeakMethod` does not extend the life of
   `self`: when the last ordinary reference goes away, the entry is removed
   by the bus's callback (0 live graphs after 50 requests in ★ Bonus A). The
   difference from `finally`: `finally` unsubscribes explicitly and
   deterministically (even when someone holds the graph for another reason);
   `WeakMethod` depends on nothing else holding it, works only for bound
   methods (subscribing a lambda or a plain function raises `TypeError`; a
   plain `weakref.ref` to a lambda would die at once), and hides the missing
   unsubscribe instead of fixing it.

### ★ Bonus B (F7) — what the measurement shows

- Steps 2 and 4: the in-place optimization can work when the string being
  built has no other reference (typically a local variable in a function) —
  then CPython extends the buffer instead of copying. That is the case in
  `generate_batch_report_broken`, so `+=` is practically linear there and the
  difference in `p50`/`p95` stays within the run-to-run noise. With a second
  reference (`keep = r`), an accumulator in an attribute or a global, or
  `bytes`, copying comes back (`concat_keep` in step 4). It is not a language
  guarantee, only an implementation detail (`04a-cpu-internals.md`).
- Step 3: the top of the profile is file operations (`_io.open`,
  `JpegImagePlugin._open`, the header read), not concatenation — the
  concatenation is a tiny share of the time, so speeding it up gains about
  as much as that share (Amdahl).
- Why a "before" measurement: without it you do not know whether the change
  did anything — and, as here, whether it was needed at all. A difference is
  noise or not only once you know the scale of the fluctuation from repeated
  runs.

## Exercise 10 — The GIL

1. `ProcessPoolExecutor` sends the function and its arguments to a worker
   process through a queue, so it has to PICKLE them — with any start method
   (on macOS the default is `spawn`). Pickle stores a function by its
   importable module-level name; a lambda or a nested function has none (there
   is no stable import path), so pickling fails and you have to use a function
   defined at module level.
2. Yes, it would speed up — `time.sleep()` (and any blocking I/O) RELEASES the
   GIL while waiting, so other threads can run in the meantime. This is exactly
   the I/O-bound case, where threads in Python ARE useful.
3. Higher memory use (a separate copy of the interpreter per process), the cost
   of starting a process (slower than a thread) and the cost of serializing the
   data passed between processes (they do not share memory like threads).
4. The task is CPU-bound (we compute), and the processes spread the work
   across several cores: the CPU time (`user + sys`, 9.5 s) is about 3.8 times
   the wall-clock time (9.5 / 2.5 = 3.8), so on average almost 4 cores were
   busy. Compare `user + sys` with your sequential run: if it is about the
   same, the processes did the same work, only spread out. If `real` ≈
   `user + sys` for `sequential` and `threads` — threads give nothing (GIL);
   if `real` ≫ `user + sys` — the task waits, and then threads or `asyncio`
   help.

## Exercise 11 — Sync-in-async

1. `asyncio.sleep()` is a coroutine — at the `await` point it HANDS BACK control
   to the event loop, which can serve other tasks in the meantime.
   `time.sleep()` is an ordinary function that blocks the THREAD the event
   loop runs in — nothing else can execute until it returns.
2. It would not freeze the event loop — FastAPI runs `def` endpoints (not
   `async def`) in a separate thread pool thread (threadpool), so a blocking
   call in them blocks ONLY that one worker thread, not the main event
   loop serving the other `async def` endpoints.
3. The cpu profile showed no own samples of `fetch_image` because the thread was *sleeping*: cpu mode counts only the time when
   a thread holds the GIL and executes code, and `time.sleep()` releases the GIL. An "empty
   cpu profile" does not prove there is no problem — it means that in that window the profiler
   found no Python code running with the GIL there: the thread may be waiting (I/O, `sleep`),
   or running native code that releases the GIL, or your filter or time window is wrong (or the
   data has not arrived yet — hence the check without `endpoint` in step 7).
   The first move in such a situation is "are we computing or waiting?" (wall-clock time versus
   CPU), then the wall profile or a measurement of the `/health` latency.
4. Wall mode samples all threads, including those that do not hold the
   GIL at the moment (sleeping in `sleep`, waiting on a socket, standing in `fsync`). With
   `gil_only=True` the profiler would ask only the threads with the GIL, and exactly those threads would be
   cut out of the profile — so the threads sleeping, waiting on a socket or standing in `fsync`
   would disappear just as in cpu mode.
5. In step 8 `time.sleep` blocks the loop thread and that thread stands in `fetch_image` —
   the stack exists, so the profile sees it. In step 9 `await asyncio.sleep(2)` suspends the
   *coroutine*: it is not on any thread (the loop thread goes back to `select()` and serves
   other tasks), so there is no stack to sample — the wall profile shows the loop waiting for
   events (`KqueueSelector.select` on macOS, `EpollSelector.select` on Linux), not
   `fetch_image`. You measure waiting on an `await`
   with time: the request latency (loadgen), `curl -w '%{time_total}'` or
   the `trace` hook in `httpx` (exercise 13).
6. Blocking by `fsync` (flaw F4): `upload_image` is `async def`, and on its path
   `save_bytes` writes the file synchronously, calling `fsync` after every chunk — on the loop
   thread. `fsync` releases the GIL, so the cpu profile sees only the Python part of the
   write, while wall also shows the time the thread stands in `fsync`. You fix it in
   exercise 14.

## Exercise 12 — TCP, the shared client

1. The TCP handshake is an operation at the level of the SYSTEM/network — even if
   you had a million Python objects pointing at the same connection, what counts
   is the physical network connection; reusing the client lets the library REUSE
   a real socket instead of opening a new one.
2. Without `aclose()`, shutting down the application does not explicitly close
   the pool. While the process keeps running, its connections and other
   resources can linger, e.g. in tests that start and stop the application
   many times in one process; the server may close its side on its own (nginx
   here after 65 s of idleness). When the process exits, the operating system
   releases its descriptors anyway, so the harm is a resource leak in
   long-lived processes, not a broken shutdown. `aclose()` ties closing the
   pool to the application's lifecycle.
3. It shows the CPU work done with the GIL held: building the client and setting up
   the connection (`_connect` with the functions it calls; it can be the wider of the two).
   It misses waiting for the network (`await`: a suspended coroutine is not on the thread's
   stack) and the part of building the client that runs with the GIL released (loading the
   CA certificates in OpenSSL; `gil_only=True` skips it). In wall, look for the constructor
   and, separately, for the event loop waiting in `select`. The **connection count** settles it
   most reliably (`nginx_status`, for a checked series of 200 fetches: the estimated count is about one
   connection per fetch before the fix and only a few after it); the single-fetch time (in an earlier run of mine about 70 → 31 ms) and the
   CPU per fetch show the cost of the flaw, but do not by themselves show that
   it comes from connections.

## Exercise 13 — Fan-out

1. Because by default the first exception in any of the coroutines is propagated
   straight to the `await` on `gather` — the endpoint fails (HTTP 500) and the
   results of the other fetches are lost, even those that have already finished.
   The fetches still in progress are **not cancelled**: they keep running (and
   saving their files) after the error has been returned. `return_exceptions=True`
   or catching the error inside `_one` turns the failure into an ordinary result.
2. Because sequentiality is the *order in time* of consecutive `await`s, not work
   standing on a thread. A suspended coroutine is not on any thread's stack, so
   the profile has nothing of it to sample — you see mostly the waiting loop
   (`KqueueSelector.select` on macOS, `EpollSelector.select` on Linux), which
   tells you neither which request it is waiting for nor that the fetches go one
   by one. The request time and the `trace` hook show it directly: in the
   sequential version each request goes out only after the response to the
   previous one (each gap is one whole fetch), in `gather` all eight go out
   almost at the same time. "Stands on a thread" (`time.sleep` in an
   `async def`) differs from "a suspended coroutine" in that in the first case
   the thread really is in the function.
3. Because waiting for the network is not work for the thread. Each fetch sends
   its request and, at the `await`, gives control back to the event loop; the
   loop waits in one `select()` call for all the sockets at once and resumes the
   coroutine whose response has arrived. The GIL does not explain the gain: it
   limits several threads running Python bytecode, and here there is one thread.
   The speedup comes from OVERLAPPING the waits on I/O, not from running anything
   in parallel.
4. Without the delay there is almost nothing to overlap: what is left of the
   batch time is the local work — handling the request and saving the files
   (`save_bytes`) — and a short round trip to `origin`. `gather` does not overlap
   the local work, because it runs on the loop thread one piece after another
   (in an earlier run of mine a batch of 8 URLs took about 17–24 ms sequentially
   and about 17–19 ms with `gather`). The gain is largest with a large RTT (a
   remote API, another region), a slow upstream or many independent hosts — the
   longer the waiting relative to the local work, the more there is to overlap.

## Exercise 14 — Disk

1. The operating system buffers writes INTERNALLY regardless of how large the
   chunks you pass to `write()` are — splitting into small chunks on the Python
   side does not change what happens in the system layer anyway; all it does is
   multiply the number of syscalls.
2. Only when every chunk on its own is a useful recovery point that must survive
   a system crash or a power loss — for example an append-only log or journal,
   where each record is confirmed to someone only after it is on the device, and
   after a restart you continue from the last complete record. The death of the
   process alone is not such a case: data already handed to the OS with
   `flush()` survives it with or without `fsync`; only what is still in Python's
   buffer dies with the process. For a whole image, which is useful only when
   complete, per-chunk `fsync` gives no useful recovery point: after a crash in
   the middle the file is incomplete either way. One `fsync` at the end does not
   make the write all-or-nothing either: a crash can still leave a truncated
   file. For that you write to a temporary file, `fsync` it and move it into
   place with `os.replace()` (on Linux also `fsync` the directory).
3. `os.fsync` releases the GIL while it waits for the device, and in cpu mode
   (`oncpu=True, gil_only=True`) the profiler samples only a thread that holds
   the GIL and runs on the CPU — so a thread standing in `fsync` is invisible.
   Wall mode (`oncpu=False, gil_only=False`) also samples threads that wait
   without the GIL, and the waiting lands on `save_bytes`, the Python function
   that called `fsync`.
4. Because it is a different kind of I/O: the report OPENS many files
   (`Image.open`, `exists` and `stat` for every report row; the same 100 pool
   files over and over, probably from the page cache) and writes nothing, so
   buffering a WRITE and `fsync` have nothing to do with it. The cost comes from
   the NUMBER of file-open operations, so you can reduce it only by not opening
   the files (e.g. a metadata cache) or by shortening the report.
5. On Linux `fsync` also flushes the disk's write cache, if there is one, so on
   such a disk each of the 185 calls can cost real time; on macOS `os.fsync`
   hands the data to the drive without flushing its cache (only `F_FULLFSYNC`
   does), so it is usually much cheaper, and the whole flaw costs
   correspondingly less (compare your `os.fsync` and `F_FULLFSYNC` results from
   step 5). The real cost depends on the disk: with an SSD that protects its
   cache against power loss, or in RAM (tmpfs), even a Linux `fsync` is usually
   cheap.

## Exercise 15 — Comparing profiles

1. Because the `version` tag is set at process startup (a repeated `configure()` in a
   running process is refused: it returns `False`), and you have one instance: in a
   single process you cannot have the code with `_sepia_naive` and without it at the
   same time. The comparison requires two SEPARATE runs (a restart between them), not
   two tags at once. With two instances running side by side, each with its own
   `version` (e.g. a canary deployment), a simultaneous comparison is possible; that is
   not this setup.
2. E.g. inject the `version` tag automatically from the commit hash/release number
   in the CI/CD pipeline (instead of manually editing `tags={}` in the code),
   so that EVERY deployment tags itself with no manual work.
3. Not directly — the CPU profile shows WHERE the time is spent, but it does not
   say WHETHER that is because the code changed or because the data
   (the size/number of images) changed; you would additionally have to compare the
   characteristics of the traffic and data between the periods (e.g. request counts per
   scenario from loadgen, the sizes of the uploaded images). The profile can give a
   hint: a frame that was absent before (here `_sepia_naive`) points to a different code
   path, but data can also select a code path, so check the traffic too. In this
   exercise you know the cause from your own change; the profile and the traffic only
   have to be consistent with it.
4. Because the two runs can have a different number of requests and a different
   total sample weight: seconds depend on the load, while a function's share of the
   samples of its version shows where that version spends its sampled time (in cpu
   mode: time with the GIL held). A function that is not called in one version
   (here `_sepia_naive` in `v2-fixed`) has zero there in the returned profile. A
   smaller share of another function can come from a larger profile total, a
   smaller Self weight, or both, and a smaller Self weight need not mean a faster
   function: it may have run fewer times (with a fixed concurrency, a slower
   version can complete fewer operations overall) or processed different inputs.
   So read the shares next to both weights and the request counts per scenario.
   With 4× fewer requests, comparing seconds alone would mix two things: a function
   can show fewer seconds just because it ran fewer times. Self seconds divided by
   the operations recorded by loadgen is a descriptive ratio for that run, not the
   cost of a call or of a request that runs this function; the profile can also
   include the upload of the pool, which loadgen does not count in its summary.

## Exercise 16 — Final

The questions in this exercise concern YOUR OWN diagnosis process — there is no
single correct answer. Reference points:
1. It is hardest to separate flaws with overlapping symptoms. In this final the `/health`
   tail has at least two possible sources: sepia (F2), whose pool threads hold the GIL,
   and F6, which blocks the event loop for 0.3 s at a time. In my isolation test the tail was
   still there without F2, and about as large as in the final without F6 — so the tail
   does not show that F6 is there. The profile separates them: F2 is visible in
   cpu and wall, F6 only in wall (`fetch_image`). The second pitfall: F1 has no signal at
   all in phase A — without a separate memory phase the conclusion "memory is fine" would
   be false.
2. No single tool is enough. Pyroscope in wall mode comes closest to being
   "universal" (it shows CPU and blocking on a thread), but it does not attribute waiting on an
   `await` to the waiting request (F3: there the connection counter and timing decide), it will not show memory
   growth over time (F1: RSS and `tracemalloc`/memray) and it cannot on its own tell which
   flaws cause a symptom with more than one possible cause (you need an isolation test
   with a `/health` measurement).
3. Without a profiler you will detect: F3 (the connection counter `accepts` ≈ `requests`,
   request time), F1 (RSS grows monotonically) and, roughly, that something delays even
   trivial requests (the `/health` tail with a low median — both F2 and F6 can cause it,
   so the tail alone does not say which). A profile is truly needed to pinpoint the
   *place*: F2 (which function
   eats the processor — `_sepia_naive`), `fetch_image` as the source of the block (F6)
   and the line `images.py:91` (F1, via tracemalloc/memray); a stopwatch alone will not tell
   you where to look.
