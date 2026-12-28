# ex16 — hint 2: Which API/tool

For each symptom use the tool matched to the kind of problem:
- CPU work: Pyroscope `endpoint=filter` in cpu and wall mode;
- loop blocking: the wall profile `endpoint=fetch` (the frame of your own function) and the
  `GET /health` sensor under traffic — but be careful, the `/health` tail can have more
  than one cause;
- network: `nginx_status` (`accepts` vs `requests`) and request time — waiting on an
  `await` has no stack;
- memory: a separate phase with `thumbnails` traffic, RSS every 20 s, then `tracemalloc`
  (`PIXELFORGE_TRACEMALLOC=1`) or memray `--leaks`.
Write down observations as you go; in wall mode filter by `endpoint`.
