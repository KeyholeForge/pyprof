# ex08 — hint 1: Direction

Diagnosis: first measure RSS after successive bursts of thumbnail traffic and
after a pause (`ps -o rss= -p $PID`), then run the application under
`memray run` (without `sudo`) and do `memray flamegraph --leaks`. Fix:
`THUMBNAIL_CACHE` has to stop growing forever — you need an UPPER BOUND on the
number of entries and a strategy for removing old ones. Checking the fix: the
number of entries stays within the limit (`python check.py ex08`) — that is
the check of the fix. Separately, record whether the `size_kb` and `count` of
the allocation line in `/debug/memory` still change between readings and
whether RSS levels off under the same generator settings; these readings do
not prove the limit on their own.
