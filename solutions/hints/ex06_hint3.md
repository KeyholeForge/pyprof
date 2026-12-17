# ex06 — hint 3: Pseudocode / ready-made command

```bash
python -m timeit -n 5 -r 3 \
  -s "from PIL import Image; from pathlib import Path; from app.images import _sepia_naive; img = Image.open(sorted(Path('data/corpus').glob('*_large_*.jpg'))[0]).convert('RGB')" \
  "_sepia_naive(img)" > profiles/ex06_timeit.txt
```
Analogously for the Pillow version (`img.convert('RGB', matrix=SEPIA_MATRIX)`),
append with `>>` to the same file.
