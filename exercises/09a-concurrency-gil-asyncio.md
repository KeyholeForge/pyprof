# 09a. Reading: concurrency — the GIL, threads, asyncio

A reading, not an exercise — no tasks and no definition of done. Goal: build a
concept map before you start exercises 10–11 (Block D: GIL/asyncio). Every
concept follows this pattern:

> **Definition** → **Intuition/analogy** → **Why it matters** → **Common mistake**

Come back here whenever things stop adding up. Short definitions are in `glossary.md`.
It assumes you know the GIL from `00-theory.md` — here we go deeper into it from
the point of view of `threading`, `ProcessPoolExecutor` and `asyncio`.

---

## `threading` and the GIL: why it does not speed up pure-Python CPU-bound code

**Definition.** The `threading` module in CPython creates real operating
system threads, but in the standard build with the GIL the execution of Python
bytecode by those threads is serialized — at any given moment only ONE thread
of an interpreter holds the GIL and executes Python instructions. The holder
changes in two ways. A thread releases the GIL voluntarily during blocking
operations at the C level, such as reading from a network socket, reading a
file, or `time.sleep()`, and native code can also release it while it computes.
Or a thread that has been waiting for the GIL for the switch interval
(`sys.getswitchinterval()`, 5 ms by default; it is time-based, not a bytecode
instruction count) asks for it, and the holder hands it over at its next check;
when nobody is waiting, there is no switch. For **pure-Python CPU-bound** code
(computation in Python loops) a thread does not release the GIL on its own
while it computes — it only hands it over when another thread asks — so N
threads computing at the same time take turns in short slices, with the
additional overhead of switching the GIL between them (it can even be SLOWER
than a single thread). For **I/O-bound** code a thread releases the GIL while
it waits for a blocking operation — during that time ANOTHER thread can take
the GIL and work, which gives a real speedup in terms of throughput, even
though still only one thread at a time executes bytecode.

**Intuition.** Back to the kitchen from `00-theory.md`: the knife is the GIL
and every cook is a thread. Only the cook holding the knife can chop (execute
Python bytecode). If all the cooks only chop, more cooks chop no faster — they
take turns with the one knife, and handing it over costs a little time. A cook
who is waiting for the knife asks for it after a short while (the switch
interval), and the cook who has it hands it over at the next convenient
moment. If part of the work is waiting for the oven (I/O, `sleep`), more cooks
do help: whoever puts a dish in the oven puts the knife down, and someone else
chops in the meantime. Some work needs no knife at all (native code that
releases the GIL), and it can go on while someone else chops.

**Why it matters.** This explains flaw F5 (exercise 10,
`solutions/gil_demo.py`): pure-Python computation spread across threads does
not get faster. `py-spy dump` marks the thread holding the GIL as
`active+gil`; `py-spy top --gil --pid <PID>` (a subcommand option) keeps only
the threads that hold the GIL, so it shows who holds it, not how long the
others wait. Throughput does not grow with the number of threads, even with
many free cores. The workaround for pure-Python CPU-bound code is
`concurrent.futures.ProcessPoolExecutor` (see below) — separate PROCESSES,
each with its own interpreter and its own GIL, which can run in parallel on
different cores. Native code is a different case: Pillow releases the GIL
during parts of its work (exercises 1 and 5), so threads can help there.

**Common mistake.** "My `threading` code is slower than the single-threaded
version, so `threading` in Python is broken/useless." `threading` works fine
and gives a real speedup for I/O-bound tasks (network, disk, waiting) and for
native code that releases the GIL — not for pure-Python CPU-bound code. For
pure-Python CPU-bound code the extra overhead of switching the GIL between
threads (context switching), with no benefit from parallelism, can actually
SLOW the code down compared to the single-threaded version — this is not a
bug, it is the expected consequence of how the GIL works.

**Python without the GIL.** CPython 3.14 also ships an officially supported
free-threaded build (`python3.14t`; `sysconfig.get_config_var("Py_GIL_DISABLED")`
is `1`). In it, pure-Python threads can compute in parallel on several cores
(exercise 10 has an optional step for it), but the GIL can come back at
runtime (`sys._is_gil_enabled()` tells you; an extension that is not marked as
safe without the GIL can turn it back on), single-threaded code runs somewhat
slower, and some tools do not support it yet — `pyroscope-io` 1.4.0 has no
wheel for it — so the course uses the standard build with the GIL. Measure
your own task in both builds: it does not speed up every program. In the
kitchen: every cook gets their own knife, but they still share the pantry,
and some appliances only work under the old one-knife rule.

---

## `ProcessPoolExecutor` as a workaround for pure-Python CPU-bound code

**Definition.** `concurrent.futures.ProcessPoolExecutor` runs tasks in
separate operating system PROCESSES (not threads) — every process has its own
CPython interpreter with its own, independent GIL and its own separate memory
space. The processes can run in parallel on different CPU cores (as long as
cores are free), because they do not share the same GIL. The cost: input data
(function arguments) and the result must be **serialized** (by default with
`pickle`) and sent between the main process and the worker process through
IPC (inter-process communication) — this costs time and extra memory (data is
copied, not shared). How a worker starts depends on the platform: in Python
3.14 the default start method is `spawn` on macOS and Windows and `forkserver`
on Linux; either way the worker imports your main module again, so the
script's top-level code belongs under `if __name__ == "__main__":`. Workers do
not see the main process's objects or its later changes; by default the only
communication is what you explicitly send as an argument or result.

**Intuition.** A process is a separate kitchen with its own knife and its own
pantry. Several kitchens really can chop at the same time — as long as there
is room for all of them to work at once (free CPU cores). Opening a kitchen
takes time, so you open them once and keep them busy. Ingredients do not
travel by themselves: you pack them, carry them over and unpack them (pickle +
IPC), and the finished dish comes back the same way. The packing makes a copy:
the original stays in the first kitchen, and nobody in the second kitchen can
see what is in the first kitchen's pantry. If the dish is tiny, the packing
and carrying can take longer than the cooking.

**Why it matters.** For pure-Python CPU-bound work (like the naive sepia loop
or the prime counting in exercise 10) `ProcessPoolExecutor` is the tool for
actually using many cores — unlike `threading`, which gives no benefit for the
same task (see above). In exercise 10 you compare three modes of the same
task: sequential, 4 threads and 4 processes, and you read `real` and
`user + sys` from `time` for each. The CPU time of the parallel versions is
comparable (the processes add their startup and the IPC) — the work is the
same, only its distribution across cores changes. You do have to account for
the cost, though: for SMALL tasks (for example filtering a small image) the
per-task cost of pickling and IPC (and, for a pool you create just for one
call, starting the workers) can outweigh the gain — `ProcessPoolExecutor`
pays off when each task carries enough work relative to the data you send;
many small calls can be batched (`chunksize` in `map`).

**Common mistake.** "`ProcessPoolExecutor` is a universal replacement for
`ThreadPoolExecutor`, always safe to swap 1:1." No — because the data passed
to/from a worker process must be **picklable** (not every Python object can be
pickled — for example open file handles, locks, an `httpx.Client`, some
closures), and the serialization cost alone for large structures (for example
raw image bytes passed back and forth) can be nontrivial. In the profile it
shows up as time in `multiprocessing`'s serialization (`reduction.py`) and in
sending and receiving through queues and pipes (`queues.py`, `connection.py`),
often on a helper thread of the pool rather than on the thread that called
`map`. Swapping requires a conscious decision about the process boundary, not a
mechanical replacement of a class name.

---

## The asyncio event loop: one thread, many tasks

**Definition.** `asyncio` implements concurrency DIFFERENTLY from `threading`
— instead of many system threads, the coroutines of an application (typically)
run in ONE thread, with an **event loop** that manages many **coroutines**
(`async def`). A coroutine hands control back to the event loop at an `await`
that actually suspends (for example waiting for a socket or a timer); an
`await` on something that finishes without suspending hands nothing back. At
that moment the event loop can switch to handling another task (for example
another HTTP request) that is ready to continue (for example because its I/O
operation has finished). This is **cooperative multitasking**, not preemptive
like in `threading` — a coroutine MUST hand over control itself through such
an `await`; the event loop cannot interrupt it at an arbitrary moment. In
FastAPI, `def` endpoints are not run on the loop: they go to a thread pool,
while `async def` handlers run on the loop thread itself.

**Intuition.** The event loop is one cook working on many orders. The cook
puts a dish in the oven, sets a timer (`await`) and takes the next order; when
a timer rings (the operation is ready), the cook comes back to that dish. This
only works if the cook really walks away. A cook who stands in front of the
oven (`time.sleep`, a synchronous network call) or chops one order without a
break (a long CPU loop) holds up every other order, even the quick ones.
Writing "async" on the recipe card changes nothing if the cook still stands at
the oven. In FastAPI, `def` endpoints go to helper cooks in the back (a thread
pool), but every order is still taken and handed out by this one cook.

**Why it matters.** This directly explains flaw F6 (sync-in-async, exercise
11): if in an `async def` handler (for example in `app/main.py`) you call
something BLOCKING and synchronous — whether a naive CPU loop lasting a few
hundred milliseconds or a synchronous network call (for example
`requests.get()` instead of `httpx.AsyncClient` with `await`) — THAT operation
does not hand control back to the event loop. The event loop is
SINGLE-THREADED, so as long as the blocking call lasts, the event loop of this
single-process server CANNOT serve ANY other request — not only the current
one, ALL the others that happen to be waiting in the queue, including `def`
endpoints, because the loop has to accept their requests and send back their
responses. This differs from `threading`, where a thread blocked on I/O
releases the GIL and (as long as the pool has free threads) does not stop the
other threads. The symptom is global: the latency of ALL endpoints rises at
once, not only of the one with the block. Exercise 11 lets you measure this
on the course service with a trivial `/health` endpoint. The profile shows it
differently from latency, and it depends on the mode: a blocking CPU loop is
work on the processor, so it is visible in both modes, while a thread sleeping
in `time.sleep` is not computing, so the cpu preset has (almost) nothing to
count and only the wall preset keeps it.

**Common mistake.** "Since a function is declared as `async def`, it is
automatically non-blocking." No — `async def` on its own guarantees nothing.
If INSIDE such a function you call synchronous, blocking code (without an
`await` on an I/O operation that is actually implemented asynchronously) or
run a long computation, the event loop has no way to "squeeze in" and serve
anything else — the function is technically a coroutine, but from the point
of view of the rest of the application it behaves like an ordinary blocking
function. Asynchronous safety requires that every blocking operation inside —
I/O or a long computation — is either awaited through an asynchronous
counterpart (for example `httpx.AsyncClient.get`, not `requests.get`) or moved
off the loop thread.

---

## Are we computing or waiting? — the decision before choosing a tool

**Definition.** Before you pick a way to speed things up, establish what a
request spends its time on: **computing** (CPU) or **waiting** (network, disk,
`sleep`, a lock). The cheapest test: compare wall-clock time with CPU time for
the same scope (`time`: `real` vs `user + sys`; for a server process:
`ps -o cputime` before and after a series of requests, divided by the number
of requests — a rough per-request figure: it includes background threads such
as the profiler, and on Linux `ps` shows whole seconds, so the series has to
be long enough). CPU time adds up across threads and processes. A low CPU time
points to waiting, but it does not say what is being waited for.

**Intuition.** Keep two stopwatches. One runs only while work is being done —
chopping, or a machine running (CPU time); the other runs from the order to
the finished dish (wall-clock time). If the work stopwatch keeps up with the
order stopwatch, the cooks are working: you need another kitchen, a faster
technique or a machine that needs no knife. If the order stopwatch runs far
ahead, the cooks are mostly
waiting at the oven: the gain is in doing something else while the oven
works. With several kitchens their work stopwatches add up, so together
they can run ahead of the order clock.

**Why it matters.** The result chooses the strategy:
- *CPU ≈ wall* in a single-threaded run, or CPU ≈ wall × the number of busy
  cores when the work is spread out (we compute; exercise 10) → for
  pure-Python code threads will not help (GIL); processes can (free cores,
  tasks large enough to pay for the transfer), and so can a better algorithm
  or native code (Pillow instead of a loop, exercise 5).
- *wall ≫ CPU* (we wait; `sleep`: `real` ≫ `user + sys`) → threads and
  `asyncio` help, because waiting can be overlapped; look for gains in
  reusing connections and in parallelism (exercises 12–13), not in faster
  code.
- *the same server process, low CPU per request, and high latency* → someone
  is waiting (on I/O, a lock or a free thread in a pool) or something is
  blocking the loop: a profile in wall mode, the httpx `trace` hook,
  `/health` as an event loop probe (exercise 11).

**Common mistake.** "The CPU profile is (nearly) empty, so there is nothing to
optimize." A CPU profile with few samples is a *common symptom of waiting* (or
of native work that the `gil_only` preset leaves out), not the absence of a
problem — and the wall profile can be just as misleading if the waiting
happens on a suspended coroutine (`await`), which the profiler cannot see
because it has no stack. Time measurement (latency, `curl -w`, the `trace`
hook) fills that gap.

---

## How it all fits together (map)

```
GIL (standard build): one thread at a time executes Python bytecode
        │
        ├─ threading + pure-Python CPU-bound ── contention for the GIL,
        │       NO speedup (F5, ex. 10) ── fix: ProcessPoolExecutor
        │                        (separate processes = separate GILs,
        │                         cost: pickle + IPC + no shared memory)
        │
        ├─ threading + native code that releases the GIL ── can speed up
        │
        └─ threading + I/O-bound ── GIL released while waiting,
                                     real throughput speedup

asyncio: ONE thread, event loop, a coroutine hands over control
         at an await that suspends
        │
        └─ blocking call in async def (F6, ex. 11)
                │
                └─ the event loop STANDS STILL → ALL requests wait,
                   not only the current one (global latency jump, e.g. /health;
                   in the profile: sleep only in wall mode, a CPU loop in cpu too)

Before choosing a tool: are we computing or waiting?
(real vs user + sys, ex. 10)
```

Now move on to `10.md` (the exercise: the GIL and `ProcessPoolExecutor`).

---
