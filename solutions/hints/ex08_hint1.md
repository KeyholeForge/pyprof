# ex08 — hint 1: Kierunek

Diagnoza: najpierw zmierz RSS po kolejnych seriach ruchu na miniaturach i po
przerwie (`ps -o rss= -p $PID`), potem uruchom aplikację pod `memray run`
(bez `sudo`) i zrób `memray flamegraph --leaks`. Naprawa: `THUMBNAIL_CACHE`
musi przestać rosnąć bez końca — potrzebujesz GÓRNEJ GRANICY liczby wpisów
i strategii usuwania starych. Sprawdzenie naprawy: liczba wpisów mieści się
w limicie (`python check.py ex08`) — to jest sprawdzenie naprawy. Osobno
zapisz, czy `size_kb` i `count` linii alokacji w `/debug/memory` nadal
zmieniają się między odczytami i czy RSS przy tych samych ustawieniach
generatora się wypłaszcza; te odczyty same nie dowodzą limitu.
