# ex14 — hint 2: Which API/tool

`f.write(data)` (without a loop over `chunk_size`) + one `f.flush()` + one
`os.fsync(f.fileno())` after writing the whole thing. On macOS `os.fsync` does not
flush the disk's hardware cache (that is done by `fcntl.fcntl(fd, fcntl.F_FULLFSYNC)`),
so on Linux, on a disk with a volatile write cache, the difference in times can be
larger than on a Mac.

A signal that `fsync` blocks the loop: `upload_image` is `async def`, so during an
upload of a large file `GET /health` waits too. A measuring loop:
`for i in $(seq 30); do curl -fsS -o /dev/null -w '%{time_total}\n' 127.0.0.1:8040/health; sleep 0.2; done | sort -n`
(in parallel `python loadgen.py --scenario upload -c 4 --duration 20`, as in step 2).
