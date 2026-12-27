# ex14 — hint 1: Direction

Instead of splitting the write into chunks and calling `flush()` + `fsync()` after
each one, write the **whole data with a single `write()`** and synchronize once,
at the end. Measure the effect with time (`python -m timeit` on `save_bytes`) and
with the profile in wall mode — in cpu mode `fsync` is much less visible.
