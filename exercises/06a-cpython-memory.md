# 06a. Reading: CPython memory internals

A reading, not an exercise — no tasks and no definition of done. Goal: build a
concept map before you start exercises 7–9 (Block C: memory). Every concept
follows this pattern:

> **Definition** → **Intuition/analogy** → **Why it matters** → **Common mistake**

Come back here whenever things stop adding up. Short definitions of the related
terms are in `glossary.md`.
It assumes you know reference counting, the generational GC and pymalloc from
`00-theory.md` — here we go deeper into those topics from the point of view of
specific diagnostics.

---

## `sys.getsizeof` vs the real size of an object

**Definition.** `sys.getsizeof(obj)` returns the object's *shallow* size: the
bytes taken by the object ITSELF — its header (among other things the pointer
to the type and the reference counter `ob_refcnt`) plus its direct data, plus
the garbage collector's overhead if the object is of a type managed by the GC
(containers such as lists, dicts and tuples — even when the GC is not
currently tracking that particular object). It does NOT follow references, so
it does not count the objects that the given object refers to. Every Python
object carries a header overhead — even an empty `object()` has a non-zero
shallow size (it depends on the build) before you add anything "useful". For
containers (list, dict, tuple) `getsizeof` counts the container ITSELF (its
own structure with references to the elements — for a dict, its hash table),
NOT the elements inside it.

**Intuition.** Picture an office: a binder is an object, and a note saying
"see binder B" is a reference. A list is an index binder full of such notes.
`getsizeof` weighs only the index binder — its cover and its notes — not the
binders the notes lead to. To find out how much everything weighs, follow
every note and weigh each binder once, even if several notes point to it. Even
an empty binder has a cover, just as even an empty `object()` has a non-zero
size.

**Why it matters.** Summing `sys.getsizeof` over the elements of a container
can give too low or too high a number: it leaves out the container itself and
anything nested deeper, and it counts an object several times if several
elements refer to the same object. A correct recursive estimate counts each
distinct object once, including the container. Even then it is the size of
the object graph — not how many bytes removing it would free, and not the
process RSS. For small objects the result is dominated by the header overhead
rather than by the "useful" data; that overhead is a real cost, not a
measurement error. In `app/images.py::THUMBNAIL_CACHE`
(`dict[tuple[str, int], bytes]`) each key is a tuple `(image_id, size)`: the
tuple, the `image_id` string and the `size` int are separate objects with
their own headers (some can be shared — CPython, for example, keeps a single
copy of each small int from −5 to 256). The value is `bytes` — the encoded
JPEG thumbnail; its length depends on the image and the requested size. To
find where the cache's memory comes from you do not sum `getsizeof` by hand
over thousands of entries — you use `tracemalloc` (in exercise 7 you
implement `app/profiling.py::get_memory_snapshot` with it). `tracemalloc`
records every traced memory block together with the place in the code
(file + line) that allocated it, and can group the blocks by that line — so
traced thumbnail allocations show up as a few allocation lines, not as
thousands of objects. These grouped blocks are not a list of cache entries,
and the profile does not tell you who holds them. Note: tracemalloc points to the line where the bytes' memory block was
**allocated** (or last resized), not to the line where they were put into the cache — in `get_thumbnail` the
thumbnail data is typically attributed to `data = buf.getvalue()`. The number
of blocks from that line (`count`) is a clue to how the cache grows, not its
number of entries: blocks need not correspond one-to-one to cache entries
(`00-theory.md`), and only allocations made after tracing started are visible.
Check the number of entries directly: `len(THUMBNAIL_CACHE)`.

**Common mistake.** "`sys.getsizeof(THUMBNAIL_CACHE)` will tell me how much
memory the whole thumbnail cache takes." No — it returns only the size of the
dict structure itself (the hash table), without the keys and the `bytes`
values stored in it, which in this case are by far the larger part. A
recursive sum (each distinct object once) gets closer, but it still ignores
the allocators' own overhead (see pymalloc and arenas in `00-theory.md`) and
it is not the RSS.

---

## Why an unbounded cache grows without bound

**Definition.** A cache with no eviction mechanism (removal of entries) — no
capacity limit (maxsize) with eviction, no TTL (time to live) that actually
removes expired entries, nothing similar — keeps growing for as long as new,
distinct keys keep arriving. Its entries are LIVE references held by a
container that is itself global and lives for the whole lifetime of the
process: as long as an entry is in the dict, its value is reachable from a
global root, so its refcount cannot drop to zero on its own. The GC will not
do anything here either: it reclaims only objects that are no longer
reachable, and these are reachable through an ordinary, live reference from a
global dictionary.

**Intuition.** In the same office, the board of cases in progress is the
global root, and the office manager is the garbage collector. The global
name of a module-level dictionary is a note pinned to that board for as long
as the office is open; it leads to a binder with tabs, the dictionary itself.
For every new key a clerk adds a new tab, for
a key that is already there the clerk uses the existing tab, and nobody ever
takes a tab out. On a round, the manager starts at the board, follows the note
to the binder and reaches every tab — so everything is reachable and nothing
goes to the archive. "No longer useful to us" is not the same as "unreachable
for the manager": tabs nobody will ask for again still take up space.

**Why it matters.** This is the exact mechanism of flaw F1 in
`app/images.py::THUMBNAIL_CACHE`. The key is `(image_id, size)`. The load
generator uploads a pool of images when it starts (100 by default) and then
requests `GET /images/{id}/thumbnail?size=N` with a random ID from that pool
and a random size from 32–384 — about 35 thousand possible combinations per
run (the `thumbnails` scenario with the default pool). Every key not seen
before adds one entry once a thumbnail has been generated for it, a repeated
key is served from the cache, and nothing is ever removed. The generator draws
with replacement: while few keys from the pool are cached, a new key is
likely; as the key space fills up, repeats become more likely. The next run of
the generator uploads a fresh pool of IDs; every new key from that pool adds
one entry once a thumbnail has been generated for it.

How you see it: measure RSS separately — it is the process's resident memory,
not the size of live Python objects. With tracing started before the
traffic, compare `tracemalloc` snapshots (`GET /debug/memory`, exercise 7)
taken at comparable points: as new thumbnails are allocated and retained, the
snapshots can show a rising size of live traced allocations attributed to lines in
`images.py`; check the number of entries separately.
`memray flamegraph --leaks` (a report generated from a
`memray run` capture file) shows where the traced blocks that were allocated
during the capture and not freed by its end came from — this can include
thumbnail data allocated during the capture and still held by the cache at
its end. One such graph shows the state at the end of the capture, not a
trend, and not the reference that keeps a block alive (the width of a frame
is memory, not time).

The fix (exercise 8) is a capacity limit with eviction — for example
`functools.lru_cache` with `maxsize` (LRU eviction: when the cache is full, the
least recently used entry is removed) or your own cache that bounds the number
of entries (a TTL alone bounds the age of entries, not their number). Eviction
removes the cache's reference; the thumbnail is freed once no other strong
reference to it remains (for example a response that is still being sent).
Freed memory goes back to the allocator, which may reuse it — it does not
necessarily go back to the operating system (with the default allocator,
requests larger than 512 B, such as the buffers of multi-kilobyte thumbnails,
go to the system allocator; small objects such as the key tuples normally use
pymalloc arenas; see `00-theory.md`). The limit caps the number of entries,
not their bytes or the rest of the process's memory, so measure RSS
separately: do not expect it to drop back to the starting value; under
comparable traffic check whether its growth levels off — an RSS **plateau** —
and check the number of entries directly.

**Common mistake.** "A cache only becomes a problem when it is really huge, so
the small repro in exercise 8 will not show anything." It is not about the
absolute size, it is about the TREND — but only if the traffic really adds new
keys. Our load generator draws from many possible keys (every image in the
pool × sizes 32–384), so a fresh run can add many entries; in exercise 8 check
the number of entries directly. If the traffic asked over and over for the
same 10 thumbnails, it could add at most 10 new entries and the same code
would not "leak" at all. After the fix the number of entries cannot exceed
the configured limit. Under comparable traffic, measure RSS separately and
check whether it levels off (a plateau) rather than expecting it to return to
the start; RSS also depends on the size of the entries and on the rest of the
process.

---

## Cache, leak, backlog — three things that grow

**Definition.** Three different mechanisms produce the same symptom (growing
memory), and they are cured in completely different ways. They can also occur
at the same time:

| | what grows | what the growth depends on | after the limit / after traffic stops | typical evidence |
|---|---|---|---|---|
| **unbounded cache** (our F1) | number of entries | number of *distinct keys* | with a limit — the number of entries cannot exceed the limit (check RSS separately for a plateau) | the number of entries (`len(cache)`) follows the number of distinct keys; repeated keys add nothing |
| **true leak** (a forgotten reference: a registry/subscriber; or native memory in a C extension) | number of live objects (or native memory) | the amount of work done, including identical requests | does not drop | the number of live objects (or outstanding native allocations) is higher after each completed batch of identical work, with nothing queued |
| **backlog** (a queue of work) | queue of tasks/connections | arrivals exceeding completions | the queue drains when traffic stops (RSS need not drop) | queue length grows together with latency |

**Intuition.** The same office, three ways a pile can grow. A cache is the
binder with tabs: it grows only when a new key arrives, so repeating the same
requests adds nothing. A leak is a distribution list pinned to the board:
after every completed job a clerk adds that job's binder to the list, and
nobody ever crosses it off — the list grows with every job, identical jobs
included, and does not shrink when the work stops. A backlog is the in-tray:
cases arrive faster than the clerks handle them, and the tray empties once
they stop arriving.

**Why it matters.** Under controlled traffic, check each signal separately. If
the number of entries follows the distinct keys and stops growing when the
keys repeat — investigate the cache (fix: limit and eviction, exercise 8). If
queued work grows while arrivals exceed completions, and drains after arrivals
stop — it is a backlog; a memory profile can show where the queued objects
were allocated, but not who holds them or why, you have to measure the queue
and the throughput. If the number of live objects (or outstanding native
allocations) keeps rising from one completed batch of repeated work to the
next, with the queue drained — look for who holds them (or investigate native
allocations). Repeating the same requests is a useful clue, not a verdict on
its own: identical requests can also feed a queue faster than it is served,
and a leak can sit on a path your requests never take. In pixelforge you have
the first two cases: an unbounded cache (F1, exercise 8) and a true leak (F1b,
exercise 9: a graph built on every request and registered in a global event
bus); you recognize a backlog from the description.

**Typical sources of leaks in Python** (the same mechanism: a live reference
path from a global root to objects the program no longer needs): registries
and lists of subscribers (event buses, signals, metrics) without
unregistering; bound methods and closures put into a global list (a bound
method holds `self`, a closure holds the variables it captured);
`functools.lru_cache` on a method (the key contains `self`, so the cache keeps
the instances alive — a problem when they should die sooner); logging
handlers added on every request; objects built per request and registered
globally. The tool for the question "who holds it?": `gc.get_referrers` — it
lists the direct referrers among GC-tracked containers; a debugging aid, not a
full reference graph.

**Common mistake.** "Memory is growing, so it is a leak." Growth alone does not
tell you which mechanism it is — from the outside a true leak, an unbounded
cache and a backlog look the same. And "fixing the leak" by restarting the
process every hour hides the problem instead of solving it.

---

## A "memory leak" in the C sense vs the Python sense

**Definition.** In languages without automatic memory management (C, C++) the
classic example of a "memory leak" is: memory was allocated (`malloc`), nobody
ever called the release (`free`), and the pointer to it has been lost — the
program can no longer reach the block, and it stays allocated until the
process ends. In Python code a "memory leak" usually means something else:
unintended retention. The memory is NOT lost in the technical sense — there is
still a live reference path to objects the program no longer needs, and it
could be removed — but nobody does it, so the objects never reach refcount=0
and are never freed. This is not a memory-management error at the
allocator/system level — it is a bug in the program's logic: someone forgot to
remove the reference, or did not bound the structure that holds it. In the
broad, everyday sense ("somebody somewhere holds a reference longer than they
should", `00-theory.md`) this also covers an unbounded cache like F1; in the
narrow sense of the previous section F1 is a cache, and F1b is the true leak.

**Intuition.** A leak in the C style is a box that a C extension took from the
building's storeroom — outside the office manager's inventory — and then lost
the only slip with its shelf number. Nobody can find it, the manager does not
even know it exists, and it stays there until the office closes (the process
ends); only a stock-take of the storeroom (tools working at the
`malloc`/`free` level) finds it. A leak in the Python style is a binder that a
note on the board still leads to (a reference path from a global root): the
manager reaches it on every round, so it may not be taken away. Someone COULD
take the note down — but nobody does, because the program never says "I no
longer need this".

**Why it matters.** This distinction changes the strategy of diagnosis and
fix. Diagnosing a C-style leak requires tools that track allocations/releases
at the `malloc`/`free` level (Valgrind and the like, outside the scope of this
course). Pure Python code rarely causes this kind of leak, because the
interpreter manages the memory of Python objects — but C extensions can.
Diagnosing a Python-style leak (and an unbounded cache such as F1) comes down
to asking: **"who holds the reference and why was it not removed?"** — the
answer usually lies in a data structure (a global dict, a list, a registry, a
cache) with no cleanup mechanism. The tools come in two steps: first something
that shows live allocations attributed to a place in the code over time
(`tracemalloc` snapshots taken at comparable points in the workload,
comparable `memray` captures) — it tells you *who allocated* what keeps
accumulating; then `gc.get_referrers` for *who holds* it. Not a low-level
memory debugger. The fix is usually some form of: (1) an explicit
`del`/overwriting of the reference, or unregistering (unsubscribing) from a
global registry, (2) bounding the size of the structure (a limit with
eviction — as in the fix for F1), (3) weak references (`weakref`) where the
lifetime of the object should follow something else, not the mere fact of
being in a cache.

**Common mistake.** "I have a GC, so a memory leak in Python is impossible."
Quite the opposite — the cyclic GC (generational in the course's CPython
3.14.10; other versions in `00-theory.md`) exists to reclaim reference CYCLES
that are no longer reachable (objects referring to each other that no live
path from a root reaches any more). What decides is reachability, not the
presence of a cycle: CPython does not free a reachable object, whether or not
it is part of a cycle. A "live global dict without eviction" holds its entries
through the most ordinary, valid, live reference from a root (the module's
global scope) to the data. The GC will never free such an entry, because from
its point of view everything is correct: the object IS still reachable, the
program just never decided to stop using it.

---

## How it all fits together (map)

```
sys.getsizeof(obj) ── shallow size of the object ITSELF (header + direct data
        │              + GC overhead for types managed by the GC)
        │              does NOT follow references into the container's contents
        │
        ├─ where the memory comes from: tracemalloc (ex. 7) / memray
        └─ how much is resident: RSS (measured separately)

THUMBNAIL_CACHE without a limit (F1)
        │
        ├─ every entry = a live reference from a global dict
        ├─ reachable from a global root → refcount never drops to zero on its own
        ├─ the GC will not help (it frees only what is unreachable)
        │
        └─ a cache, not a true leak; a "leak" only in the broad Python sense:
           memory is TECHNICALLY reachable, but nobody removes the reference
           (≠ a lost pointer as in C; the true leak in this course is F1b)

Fix: limit + eviction → bounded number of entries → an evicted entry loses the
     cache's reference → freed when no other reference remains → the allocator
     may reuse the memory → measure RSS separately: look for a plateau, not a
     drop (see 00-theory)
```

Now go on to `07.md` (the exercise: `tracemalloc` and `GET /debug/memory`).

---
