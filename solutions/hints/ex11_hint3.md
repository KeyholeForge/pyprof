# ex11 — hint 3: Pseudokod / gotowa komenda

```python
def init_profiling(app_name, server_address, tags=None, wall=False):
    resolved_tags = {**(tags or {}), "tryb": "wall" if wall else "cpu"}
    pyroscope.configure(
        application_name=app_name,
        server_address=server_address,
        sample_rate=100,
        oncpu=not wall,
        gil_only=not wall,
        tags=resolved_tags,
    )
    _STATE.update(
        configured=True, application_name=app_name,
        server_address=server_address, tags=resolved_tags, wall=wall,
    )
```

Test W6 (po dodaniu `time.sleep(2)` na początku bloku `_instrumented` w
`fetch_image` i restarcie aplikacji):

```bash
URL=http://127.0.0.1:8041/img_0000_small_shapes.jpg
for i in 1 2 3 4; do
  curl -s -o /dev/null -X POST 127.0.0.1:8040/images/fetch \
    -H 'Content-Type: application/json' -d "{\"url\":\"$URL\"}" &
done
sleep 0.3
curl -s -o /dev/null -w '/health: %{time_total}s\n' 127.0.0.1:8040/health
wait
```

Pełne rozwiązanie: `solutions/ex11_profiling.py` (= `solutions/exFINAL_profiling.py`).
