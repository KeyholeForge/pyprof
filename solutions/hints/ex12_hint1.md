# ex12 — hint 1: Direction

The `httpx.AsyncClient` must live **longer than a single function call** —
create it once in `lifespan` (`app/main.py`) and store it in `app.state`, instead
of creating it inside `fetch_one`. The proof of the fix is the **connection
count** (`curl -s http://127.0.0.1:8041/nginx_status`), not the width of a frame
in the profile.
