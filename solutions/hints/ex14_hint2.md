# ex14 — hint 2: Które API/narzędzie

`f.write(data)` (bez pętli po `chunk_size`) + jedno `f.flush()` + jedno
`os.fsync(f.fileno())` po zapisie całości. Na macOS `os.fsync` nie opróżnia
sprzętowego cache dysku (to robi `fcntl.fcntl(fd, fcntl.F_FULLFSYNC)`), więc na
Linuksie, na dysku z ulotnym cache zapisu, różnica czasów może być większa niż na
Macu.

Sygnał, że `fsync` blokuje pętlę: `upload_image` to `async def`, więc podczas
uploadu dużego pliku `GET /health` też czeka. Pętla pomiarowa:
`for i in $(seq 30); do curl -fsS -o /dev/null -w '%{time_total}\n' 127.0.0.1:8040/health; sleep 0.2; done | sort -n`
(równolegle `python loadgen.py --scenario upload -c 4 --duration 20`, jak w kroku 2).
