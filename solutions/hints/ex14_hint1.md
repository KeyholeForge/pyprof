# ex14 — hint 1: Kierunek

Zamiast dzielić zapis na kawałki i wołać `flush()` + `fsync()` po każdym, zapisz
**całe dane jednym `write()`** i zsynchronizuj raz, na końcu. Skutek zmierz
czasem (`python -m timeit` na `save_bytes`) i profilem w trybie wall — w trybie cpu
`fsync` widać dużo słabiej.
