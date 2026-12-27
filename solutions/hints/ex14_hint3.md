# ex14 — hint 3: Pseudocode / ready-made command

```python
def save_bytes(path, data, chunk_size=8192):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
```

Measuring `save_bytes` on the largest image in the corpus (from the repo directory):

```bash
python -m timeit -s "from pathlib import Path; from app import storage; d = Path('data/corpus/img_0072_large_checkerboard.jpg').read_bytes(); p = Path('data/uploads/pf_save.bin')" "storage.save_bytes(p, d)"
```

Full solution: `solutions/storage_snippets.py`.
