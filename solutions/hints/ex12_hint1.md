# ex12 — hint 1: Kierunek

Klient `httpx.AsyncClient` musi żyć **dłużej niż jedno wywołanie funkcji** —
stwórz go raz w `lifespan` (`app/main.py`) i zapisz w `app.state`, zamiast
tworzyć go wewnątrz `fetch_one`. Dowód naprawy to **liczba połączeń**
(`curl -s http://127.0.0.1:8041/nginx_status`), nie szerokość ramki w profilu.
