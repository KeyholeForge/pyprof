# ex16 — hint 2: Które API/narzędzie

Dla każdego objawu użyj narzędzia dopasowanego do rodzaju problemu:
- praca CPU: Pyroscope `endpoint=filter` w trybie cpu i wall;
- blokada pętli: profil wall `endpoint=fetch` (ramka własnej funkcji) i czujnik
  `GET /health` pod ruchem — ale uważaj, ogon `/health` może mieć więcej niż
  jedną przyczynę;
- sieć: `nginx_status` (`accepts` vs `requests`) i czas żądania — czekanie na
  `await` nie ma stosu;
- pamięć: osobna faza z ruchem `thumbnails`, RSS co 20 s, potem `tracemalloc`
  (`PIXELFORGE_TRACEMALLOC=1`) albo memray `--leaks`.
Zapisuj obserwacje na bieżąco; w trybie wall filtruj po `endpoint`.
