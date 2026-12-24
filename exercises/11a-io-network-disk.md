# 11a. Reading: I/O — network, disk and the limits of the profiler

A reading, not an exercise — no tasks and no definition of done. Goal: build a
concept map before you start exercises 12–14 (Block E: network/disk) and
**know what a sampling profiler will not show you**, so that you reach for the
right tool in this block. Every concept follows this pattern:

> **Definition** → **Intuition/analogy** → **Why it matters** → **Common mistake**

Come back here when things stop adding up. Short definitions are in `glossary.md`.
It assumes you know on-CPU/off-CPU from `00-theory.md` and exercise 11 (wall
mode chosen at process startup). This reading explains mechanisms, not results:
you will measure the numbers yourself in exercises 12–14. The analogies use the
kitchen from `00-theory.md` and `09a` (a cook = a thread, the knife = the GIL,
one cook serving many orders = the event loop); they are an intuition, not a
description of the implementation.

---

## The cost of opening a TCP connection vs keep-alive/connection pooling

**Definition.** Before two programs exchange data over TCP, they perform a
**three-way handshake** (SYN, SYN-ACK, ACK) — an exchange of packets that
establishes the connection before a single byte of actual data flows. It costs
the client about one RTT (round-trip time — the time it takes a packet to reach
the other side and come back) before it can send the request. With HTTPS a TLS
handshake follows: one more round trip with TLS 1.3, two with TLS 1.2 (session
resumption can shorten it). On loopback the RTT is close to zero, so there a new
connection costs mostly CPU work, not travel time. **Keep-alive** (persistent
connections, the default in HTTP/1.1) means the connection is **not closed**
after the response and serves further requests to the same host. **Connection
pooling** is the client-side management of such a pool of open connections (in
`httpx` the `AsyncClient` object does it). The pool has limits and closes
connections that stay idle for too long.

**Intuition.** A connection is a phone line to a supplier. Opening it is
dialling the number and exchanging greetings before the first order can be
placed — that is the handshake, and the farther away the supplier, the longer it
takes (the RTT). Keep-alive is not hanging up: the next order goes down the same
line. The pool is a few phones on the wall with lines that are still open, ready
for the next call; a line that stays silent for too long gets hung up. A new
`httpx.AsyncClient()` per request is buying a new telephone for every call: you
pay for the phone itself (CPU work: building the client) and you dial again (a
new handshake). And a supplier who hangs up after every order makes you dial
again even with the phone on the wall: keep-alive needs both sides.

**Why it matters.** This is the mechanism of flaw F3a in `app/fetch.py::fetch_one`:
the function creates a **new** `httpx.AsyncClient()` on every call, so the pool
has no chance to reuse anything. In exercise 12 you will count the connections
and measure the request time and the CPU per request before and after the fix.
Part of that CPU cost is **building the client**: `httpx.AsyncClient()` creates
an SSL context even when you connect over plain HTTP.

What this means for diagnosis: **in the CPU profile the constructor's frames
take only a small share of the samples** (`create_default_context`,
`AsyncClient.__init__`), because the rest of the cost is *waiting* for the
network — and that is not CPU work. In the wall profile the constructor is
wider, but it is still surrounded by idle waiting. That is why **the deciding
signal is the number of connections** (`/nginx_status` on the server side,
`lsof` on the client side, the `trace` hook in `httpx`), and second the request
time and CPU per request — not a wide `connect` frame in the flame graph.

**Common mistake.** "`async with httpx.AsyncClient() as client:` is the
standard, safe pattern — it is in the documentation." It is the right pattern
for a short script with a single request. In a long-lived server application
(every HTTP request enters this function anew) the client should be created
**once** (e.g. in `lifespan`) and reused. A second trap: "since there is
keep-alive, every connection stays open" — the pool reuses a connection only if
the server does not close it (`python -m http.server` speaks HTTP/1.0 by default
and closes the connection after every response; that is why the `origin` in
this course is nginx).

---

## Sequential vs parallel fan-out

**Definition.** **Fan-out** is a situation in which one request triggers many
independent I/O operations (here: fetching many URLs). A **sequential** fan-out
runs them one after another — time ≈ the sum of the times. A **parallel** one
(in `asyncio`: `asyncio.gather(*coroutines)`) starts them all at once and waits
for the full set — time ≈ the time of the slowest operation. That is a model for
independent operations without a shared bottleneck: `gather` overlaps the
*waiting* on one thread, it does not run CPU work in parallel, and the limits of
the connection pool and of the server also cap how many operations really run
at once. So as not to flood the target server or your own resources,
parallelism is combined with a concurrency limit (`asyncio.Semaphore(N)`).

**Intuition.** Sequentially: the cook phones the first supplier, and this order
waits for that delivery before the next call is made. The cook is not standing
idle — they work on other orders in the meantime — but this one order collects
all the waits one after another. In parallel: the cook places all the calls at
once, over several lines, and the order is ready when the last delivery
arrives. Parallel calls need several lines at the same time: with HTTP/1.1 each active
request needs its own line, and the pool reuses a free one or opens a new one. The number of phones on the
wall (the pool limit) and the number of simultaneous calls you allow yourself
(`Semaphore`) are two separate limits.

**Why it matters.** This is the mechanism of flaw F3b in `fetch_batch`. In
exercise 13 you will measure a batch of URLs in three states: with both flaws,
after fixing only the client, and after adding `gather`. Notice two things.
First, **parallelism pays off only when there is something to wait for**: with
an origin without a delay (RTT ≈ 0), `gather` has little left to shorten.
Second, you **will not see this flaw as a wide frame in the profile** — the
request time consists of many consecutive `await`s, and a suspended coroutine is
not on any thread's stack (section below). You prove it with time: the request latency and the
`trace` hook in `httpx`, which shows that the requests start *one after
another*, each after the previous response, and after the fix *almost at the
same time*.

**Common mistake.** "Unbounded `asyncio.gather` is always better." An unbounded
fan-out over thousands of URLs can overload the target server and exhaust your
own resources (for example file descriptors when every request opens its own
connection); in practice it is combined with a `Semaphore`. A shared `httpx`
client limits itself as well: by default at most 100 connections in its pool
(`httpx.Limits`), and a request that waits longer than the pool timeout (5 s by
default) for a free connection fails with `PoolTimeout`. Above that limit, the
time is no longer that of the slowest operation.

---

## Disk write buffers and the cost of fsync

**Definition.** `f.write()` on a Python file object first fills the file
object's buffer inside your process. `f.flush()` hands that buffer to the
operating system, which keeps it in the **page cache** in RAM and writes it to
the storage device later, in bulk, so it is not necessarily on disk yet.
`os.fsync(fd)`
asks the system to push the file's data to the device and **blocks the calling
thread** until the system reports that it is done. This is the basis of
durability (the data should survive a crash or a power loss), at the price of
latency. How strong the guarantee is depends on the system and the disk (fact 2
below).

Two facts that are easy to forget. (1) **`fsync` releases the GIL** while it
waits, so in cpu mode (`oncpu=True, gil_only=True`, exercise 1) a thread
standing in `fsync` is *invisible*: it neither holds the GIL nor computes. You
see it only in wall mode. `pyroscope-io` 1.4.0 records no native frames, so that
time lands on the Python function that called `fsync`. (2) **On macOS `fsync()`
does not flush the disk's hardware cache** — only `fcntl(fd, F_FULLFSYNC)` does
(Python's `os.fsync` calls plain `fsync()`). A plain `fsync` is therefore
usually much cheaper there than a full flush, and the same flaw can cost far
less on macOS than on a Linux machine whose `fsync` waits for the disk. The real
cost depends on the system, the file system and the disk.

**Intuition.** The cook first puts the finished boxes on their own tray
(`f.write()`: the buffer in your process). `f.flush()` is carrying the tray to
the counter at the storeroom door: the storekeeper (the operating system) has
taken the goods and will carry them to the shelves later, in bulk, but they are
not on a shelf yet (the page cache). `os.fsync` is calling the storekeeper and
standing at the door until they confirm that the goods are on the shelf. While
waiting, the cook puts the knife down (the GIL is released), so other cooks can
chop — but this cook takes no orders. `fsync` after every chunk is calling the
storekeeper after every box.

**Why it matters.** This is the mechanism of flaw F4 in
`app/storage.py::save_bytes`: writing in chunks of 8 KB with `flush()` +
`fsync()` after each. Each 8 KB chunk costs one `fsync`, so a large file means
hundreds of them and a small file only a few: the flaw grows with the number of
chunks. You will measure it in exercise 14. In the profile, the waiting in
`fsync` shows up only in wall mode (fact 1 above); in exercise 14 you will
compare both modes.

The most important link to exercise 11: `upload_image` is `async def`, and
`save_bytes` is synchronous and runs directly on the loop thread — so **every
`fsync` freezes the event loop** (this is the third kind of blocking, after
`sleep` and CPU-bound work): the cook who stands at the storeroom door is the
one who takes and hands out all the orders. Under parallel uploads, the
`/health` latency rises and the throughput falls; exercise 14 measures both
before and after the fix.

**Common mistake.** "Without `fsync` the data is not safe, so let's call it
after every chunk." For a whole file that is useful only once it is complete,
syncing each chunk buys you no useful recovery point (an incomplete file is
incomplete anyway), and multiplies the cost. Flush the buffer at the end and use
the sync operation your system requires (on macOS, see fact 2 above).

---

## Limits of a sampling profiler: what even wall mode will not show

**Definition.** The profiler in this course (`pyroscope-io`, 100 Hz by default)
reads the stack of every thread every 10 ms: "what is your stack right now?"
(in cpu mode it then keeps only the threads that are on the CPU and hold the
GIL). All it knows is **thread stacks**. Three limits follow from this:

1. **A suspended coroutine is not on any thread's stack.** When `await client.get(...)`
   waits for the network, the coroutine is just an object in memory that keeps its
   own frame; the loop thread goes off to serve other tasks or stands in `select()`. Waiting on an `await`
   **does not exist** in any stack profile — neither cpu nor wall. At most you
   see the loop thread standing in `select()`. If the `await` waits for work
   handed to another thread (`asyncio.to_thread`, `run_in_executor`), that
   thread's stack can be sampled; what is on no thread's stack is the suspended
   coroutine itself. Wall does show, however, *blocking* calls executed **on the loop
   thread** (`time.sleep` in an `async def`, a write with `fsync`, a long CPU
   loop), because then the thread really stands in that function.
2. **Tags are per thread.** `tag_wrapper` sets the tag on the **thread**. `def`
   endpoints (thumbnails, filters, reports) run in pool threads, one request at
   a time per thread, so the tag marks that thread's samples while the tagged
   block runs, though not necessarily everything the request costs. `async def`
   handlers (upload, fetch, fetch-batch) share one loop thread, so the tags of
   concurrent requests mix: while one request's tag is set, the loop thread's
   samples from other requests' work and from its waiting in `select()`
   (`KqueueSelector.select` on macOS, `EpollSelector.select` on Linux) are
   counted under it too.
3. **Idle threads are sampled too (wall).** Pool threads waiting for a task
   (`Condition.wait`) and the loop in `select()` can make up a large part of the
   samples of the whole service in wall mode (how much depends on the number of
   pool threads and on the traffic). That is not load, it is background. When a thread
   handles one request at a time, filter by `endpoint`; on a shared loop, search by function name.

**Intuition.** The profiler is a photographer who takes a picture of the
kitchen every 10 ms and notes what each *person* is doing (the stack of each
thread). In wall mode they note everyone: also the helpers sitting in the back
and waiting for work (`Condition.wait`) and the cook at the hatch waiting for a
timer or a new order (`select()`); in cpu mode only the cook holding the knife.
A cook standing at the storeroom door (`fsync`) or in front of the oven
(`time.sleep`) is a person, so they are in the wall photos. An order that waits
for a delivery is a slip hanging on the rail: it is in the kitchen, but it is not
a person, so it is not in the notes. If the cook hands a job to a helper
(`asyncio.to_thread`), the helper is in the wall photos (and in cpu ones only
while holding the knife). And the tag is a slip
pinned to the cook's apron, not to the dish: a cook serving many orders wears
it while working on the others too.

**Why it matters.** It settles **what to measure with**. What occupies a
thread (sleep, CPU, fsync) — the wall profile; for computation also the cpu profile. Waiting on an `await` (network,
F3) — **time**:

| question | tool | note |
|---|---|---|
| how long does a request take? | loadgen latency, `curl -w '%{time_total}'` | the cheapest measurement |
| is the loop blocked? | `GET /health` in parallel with traffic | event loop probe: a trivial endpoint that answers in ms in a healthy application |
| is the waiting sequential or parallel? | the `extensions={"trace": ...}` hook in `httpx` (an `async def` callback with `AsyncClient`) | shows the order of events (`connection.connect_tcp.started`, `http11.send_request_headers.started`) |
| how many connections? | `/nginx_status` (server), `lsof -iTCP:8041` (client) | a count, not a time (`accepts` counts all connections since start, `lsof` only those open now) |
| what is the CPU doing? | cpu profile | here the footprint of the constructor is small |

The `python -m asyncio pstree <PID>` tool (and `ps <PID>`, 3.14+) prints the
tree of another process's asyncio tasks with the coroutine stack of each —
something a sampling profile does not have (inside the process,
`asyncio.print_call_graph()` prints such a call graph). It reads another
process's memory just like `py-spy`, so on macOS it requires `sudo`: without it,
on 3.14.10, it ends with an "insufficient permissions" error (exercise 11, ★
Bonus).

**Common mistake.** "In wall mode I will see everything that slows a request
down." No — you will see what *stands on a thread*. A slow request without any
wide frame in the wall profile is not proof that "nothing is happening", only a
hint that you are waiting: on an `await`, or in a queue for a free thread or
connection. Grab a stopwatch.

---

## How it all fits together (map)

```
a new TCP connection (+TLS) ─ expensive, per connection
   └─ F3a: httpx.AsyncClient() per request (ex. 12)
        evidence: connection count (nginx_status, trace hook), time, CPU/request
        fix: ONE shared client for the app's lifetime

fan-out: sequential (sum) vs parallel (slowest)
   └─ F3b: a for loop in fetch_batch (ex. 13)
        evidence: request time + order of trace events (NOT a frame in the profile)
        fix: asyncio.gather (+ Semaphore)

writing: OS buffer (cheap) vs fsync (blocks the thread, releases the GIL)
   └─ F4: fsync after every chunk (ex. 14)
        evidence: time + wall profile (cpu mode does not see the wait in fsync)
        in async def: blocks the loop → /health grows (link to ex. 11)

a sampling profile sees THREAD STACKS:
   blocking on the loop thread (sleep, CPU, fsync) → yes (wall)
   a suspended coroutine (await)                   → no → measure time
   tags in async def                               → per thread, they mix
```

Now move on to `12.md` (exercise: connection count and the fix for F3a).

---
