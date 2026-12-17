# ex08 — hint 2: Które API/narzędzie

`collections.OrderedDict` przechowuje kolejność wpisów; to nasze wywołanie
`.move_to_end(key)` przy trafieniu robi z niej kolejność użycia (oznacza wpis
jako „ostatnio użyty"), a `.popitem(last=False)` usuwa wpis z początku —
najdawniej użyty (LRU). Endpoint miniatur działa w puli wątków, więc każdą
pełną operację na cache osłoń jedną blokadą `threading.Lock`.
