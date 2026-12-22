# ex09 — hint 1: Direction

Before you fix anything, check by measurement what you are dealing with:
send **the same** request several thousand times, one after another, and
watch whether memory (RSS) and the number of live objects (`/debug/objects`)
stand still or grow. If they stand still, repetition adds nothing; if the
number of live objects is higher after every completed batch, with nothing
queued, look for a leak. Then look not only for **who
allocated** (tracemalloc, memray), but above all for **who holds** the object
alive — look for a global registry that receives something from an object
built on every request.
