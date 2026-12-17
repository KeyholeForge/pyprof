# ex08 — hint 3: Pseudokod / gotowa komenda

```bash
python scripts/reset_uploads.py
memray run -o profiles/ex08_leak.bin -m uvicorn app.main:app --host 127.0.0.1 --port 8040
# w drugim terminalu:
python loadgen.py --scenario thumbnails --duration 20 -c 5
# w pierwszym: Ctrl+C (zamyka plik .bin), potem
memray flamegraph --leaks -o profiles/ex08_leak.html profiles/ex08_leak.bin
```
memray nie nadpisuje istniejących plików: użyj `-f` tylko przy ponawianiu
nagrania i raportu sprzed naprawy; zachowaj ostateczny raport sprzed naprawy
dla checkera.
`memray attach` jest opcjonalny: składnia pozycyjna,
`memray attach -o profiles/ex08_attach.bin --duration 20 <PID>` albo później
`memray detach <PID>` (nie `--pid`, nie Ctrl+C). Na Pythonie 3.14 preferuje
`sys.remote_exec` (bez `gdb`/`lldb`), ale nadal wymaga zgodnego procesu
z włączonym zdalnym debugowaniem, możliwości importu memray w tym procesie
i uprawnień do wpięcia (macOS: `sudo`).

Naprawa w kodzie: patrz `solutions/images_fragmenty.py` (`_cache_get`/`_cache_put`
z `OrderedDict`, blokadą `threading.Lock` i `MAX_THUMBNAIL_CACHE_ITEMS`).
