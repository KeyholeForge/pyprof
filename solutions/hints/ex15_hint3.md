# ex15 — hint 3: Pseudokod / gotowa komenda

```python
# app/main.py, lifespan:
profiling.init_profiling(
    app_name=config.PYROSCOPE_APPLICATION_NAME,
    server_address=config.PYROSCOPE_SERVER_ADDRESS,
    tags={"service": "pixelforge", "version": "v2-fixed"},  # pierwszy przebieg; "v1-regressed" po cofnięciu naprawy sepii
    wall=config.PYROSCOPE_WALL,
)
```

Przed każdym przebiegiem: zatrzymaj aplikację, `python scripts/reset_uploads.py`,
`PYROSCOPE_WALL=0 uvicorn app.main:app --host 127.0.0.1 --port 8040`, potem to samo
polecenie loadgenu.

Różnica udziałów funkcji między wersjami — skrypt z kroku 8 ćwiczenia:
`python profiles/compare_versions.py v2-fixed v1-regressed 40`.
Jeśli powtórzyłeś przebieg, zastąp dwa pierwsze argumenty tymi samymi wartościami
`version`, których używasz w UI, w kolejności sprzed zmiany / po zmianie.
Wynik porównania zapisz w `profiles/ex15_comparison.md`, zaczynając od pary, którą
porównałeś (jeśli powtórzyłeś przebieg, nowe wartości):

```
Before version: v2-fixed
After version: v1-regressed
```

Te dwa wiersze zapisz dokładnie w tej postaci: zwykły tekst na początku wiersza,
sama wartość, bez cudzysłowu i bez kropki na końcu. Jeśli powtórzyłeś przebieg,
zamień wartości w tych wierszach, zamiast dopisywać drugi wiersz z tym samym
kluczem.
