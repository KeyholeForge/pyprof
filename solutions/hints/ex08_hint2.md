# ex08 — hint 2: Which API/tool

`collections.OrderedDict` preserves the order of its entries; our call to
`.move_to_end(key)` on a hit is what turns it into the order of use (it marks
the entry as "most recently used"), and `.popitem(last=False)` removes the
entry at the front — the least recently used one (LRU). The thumbnail endpoint
runs in a thread pool, so guard each complete cache operation with one
`threading.Lock`.
