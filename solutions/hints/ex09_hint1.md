# ex09 — hint 1: Kierunek

Zanim cokolwiek naprawisz, sprawdź pomiarem, z czym masz do czynienia:
wyślij **to samo** żądanie kilka tysięcy razy, jedno po drugim, i patrz, czy
pamięć (RSS) i liczba żywych obiektów (`/debug/objects`) stoją czy rosną. Jeśli
stoją, powtarzanie nic nie dokłada; jeśli liczba żywych obiektów jest większa
po każdej zakończonej porcji, gdy nic nie czeka w kolejce, szukaj wycieku.
Potem szukaj nie tylko tego, **kto zaalokował** (tracemalloc, memray), ale
przede wszystkim tego, **kto trzyma** obiekt przy życiu — poszukaj globalnego
rejestru, który dostaje coś od obiektu budowanego przy każdym żądaniu.
