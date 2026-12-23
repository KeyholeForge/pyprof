# ex10 — hint 2: Which API/tool

`time python solutions/gil_demo.py <mode> <num_workers>`, modes:
`sequential`, `threads`, `processes`. The script prints its PID at startup —
use it in `py-spy top --gil --pid <PID>` (the `--gil` option belongs to the
subcommand: `py-spy --gil top` returns an error). Alternatives: `py-spy dump --pid <PID>`
(the thread with the GIL has `active+gil`) and `py-spy record --gil --threads -d 5 -r 100 -f raw -o file --pid <PID>`.
