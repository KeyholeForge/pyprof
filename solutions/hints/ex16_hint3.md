# ex16 — hint 3: Pseudokod / gotowa komenda

Struktura notatki w `profiles/ex16_diagnosis.md`, per wada:
```
## Objaw
...
## Ślad (jakie narzędzie, co dokładnie pokazało — z liczbą)
...
## Hipoteza przyczyny (moduł/funkcja, BEZ otwierania kodu)
...
```
(`python check.py ex16` sprawdza długość i liczy strzałki, `→` albo `->`, min. 8:
zapisz „objaw → ślad → hipoteza" raz dla każdej z czterech wad. Treści nie
sprawdza — porównaj ją sam z kluczem.)

Przydatne polecenia:
```bash
curl -s http://127.0.0.1:8041/nginx_status | sed -n 3p        # accepts handled requests
curl -s 127.0.0.1:8040/health                                   # pid, tryb profilera
ps -o rss= -p <PID>                                             # RSS w KB
```
Dopiero po wypełnieniu wszystkich czterech sekcji otwórz `solutions/ex16_odpowiedzi.md`.
