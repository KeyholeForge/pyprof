# ex06 — hint 3: Pseudokod / gotowa komenda

```bash
python -m timeit -n 5 -r 3 \
  -s "from PIL import Image; from pathlib import Path; from app.images import _sepia_naive; img = Image.open(sorted(Path('data/corpus').glob('*_large_*.jpg'))[0]).convert('RGB')" \
  "_sepia_naive(img)" > profiles/ex06_timeit.txt
```
Analogicznie dla wersji Pillow (`img.convert('RGB', matrix=SEPIA_MATRIX)`),
dopisz `>>` (append) do tego samego pliku.
