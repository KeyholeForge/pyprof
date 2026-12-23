# ex10 — hint 3: Pseudokod / gotowa komenda

```bash
time python solutions/gil_demo.py sequential
time python solutions/gil_demo.py threads 4
time python solutions/gil_demo.py processes 4
```
macOS: `sudo`, nowy przebieg do każdego odczytu (patrz ćwiczenie 2, jeśli `sudo` nie znajduje `py-spy`):
```bash
sudo -v
python solutions/gil_demo.py threads 4 & PID=$!; sleep 1; sudo py-spy dump --pid $PID; wait $PID
python solutions/gil_demo.py threads 4 & PID=$!; sleep 1; sudo py-spy record --gil --threads -d 5 -r 100 -f raw -o profiles/ex10_gil.txt --pid $PID; wait $PID
```
Bez `sudo` (kontener Linux, PID z `$!`, w obrazie slim nie ma `pgrep`):
```bash
docker run --rm --cap-add SYS_PTRACE -v "$PWD/solutions:/s:ro" -v "$PWD/profiles:/p" python:3.14.10-slim bash -c '
  pip install -q py-spy==0.4.2
  python /s/gil_demo.py threads 4 & PID=$!
  sleep 2
  py-spy dump --pid $PID | grep -E "^Thread"
  py-spy record --gil --threads -d 5 -r 100 -f raw -o /p/ex10_gil.txt --pid $PID
  wait $PID'
```
Próbki na wątek: `awk '{n=$NF; split($0, f, ";"); c[f[1]] += n} END {for (t in c) print c[t], t}' profiles/ex10_gil.txt | sort -rn`.
Zapisz wyniki (jeden wiersz na tryb z jego czasem) do `profiles/ex10_gil_notes.txt`.
