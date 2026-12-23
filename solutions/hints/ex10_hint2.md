# ex10 — hint 2: Które API/narzędzie

`time python solutions/gil_demo.py <tryb> <liczba_workerów>`, tryby:
`sequential`, `threads`, `processes`. Skrypt wypisuje swój PID na starcie —
użyj go w `py-spy top --gil --pid <PID>` (opcja `--gil` należy do
podpolecenia: `py-spy --gil top` zwróci błąd). Alternatywy: `py-spy dump --pid <PID>`
(wątek z GIL ma `active+gil`) i `py-spy record --gil --threads -d 5 -r 100 -f raw -o plik --pid <PID>`.
