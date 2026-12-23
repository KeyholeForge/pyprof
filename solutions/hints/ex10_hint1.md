# ex10 — hint 1: Direction

You do not need to write anything from scratch — a ready-made demo script is
waiting in `solutions/gil_demo.py`. Your task is to run it in three modes and
compare the times, and then use py-spy to see which thread holds the GIL.

Use `time` to see `real` and `user` + `sys` (in zsh: `total`, `user`, `system`) — it is the cheapest way to answer "are we computing or waiting?".
