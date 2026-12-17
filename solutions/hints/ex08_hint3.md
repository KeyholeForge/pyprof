# ex08 — hint 3: Pseudocode / ready-made command

```bash
python scripts/reset_uploads.py
memray run -o profiles/ex08_leak.bin -m uvicorn app.main:app --host 127.0.0.1 --port 8040
# in a second terminal:
python loadgen.py --scenario thumbnails --duration 20 -c 5
# in the first: Ctrl+C (closes the .bin file), then
memray flamegraph --leaks -o profiles/ex08_leak.html profiles/ex08_leak.bin
```
memray does not overwrite existing files: use `-f` only to repeat the capture
and report before the fix; keep the final pre-fix report for the checker.
`memray attach` is optional: positional syntax,
`memray attach -o profiles/ex08_attach.bin --duration 20 <PID>` or later
`memray detach <PID>` (not `--pid`, not Ctrl+C). On Python 3.14 it prefers
`sys.remote_exec` (no `gdb`/`lldb`), but it still needs a compatible target
with remote debugging enabled, memray importable there and permission to
attach (macOS: `sudo`).

The fix in code: see `solutions/images_snippets.py` (`_cache_get`/`_cache_put`
with an `OrderedDict`, a `threading.Lock` and `MAX_THUMBNAIL_CACHE_ITEMS`).
