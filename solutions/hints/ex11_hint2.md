# ex11 — hint 2: Które API/narzędzie

W `init_profiling` zamień stałe `oncpu=True, gil_only=True` na wyrażenia
zależne od `wall`: `oncpu=not wall`, `gil_only=not wall`. `gil_only=False`
jest potrzebne, bo wątki śpiące, czekające i stojące w `fsync` **nie trzymają
GIL** — przy `gil_only=True` byłyby wycięte z profilu. Do tagów dołóż
`tryb` (`"wall"` albo `"cpu"`), żeby w Pyroscope odróżnić oba przebiegi. Zapisz
też `wall=wall` w `_STATE`, żeby `status()` i `GET /health` raportowały tryb wall.

Uruchomienie: `PYROSCOPE_WALL=1 uvicorn app.main:app --host 127.0.0.1 --port 8040`.
Weryfikacja: `curl -s 127.0.0.1:8040/health` → `"tryb":"wall"`.

W UI wybierz typ profilu `process_cpu` (wall też jest pod tą nazwą — odróżnia go
tag `tryb`) i filtruj po `endpoint`. W trybie wall nie patrz na profil całego
serwisu: dużą część próbek mogą zajmować bezczynne wątki (`Condition.wait`).
