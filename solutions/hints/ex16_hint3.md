# ex16 — hint 3: Pseudocode / ready-made command

The structure of the note in `profiles/ex16_diagnosis.md`, per flaw:
```
## Symptom
...
## Evidence (which tool, what exactly it showed — with a number)
...
## Hypothesized cause (module/function, WITHOUT opening the code)
...
```
(`python check.py ex16` checks the length and counts the arrows, `→` or `->`, min. 8:
write "symptom → evidence → hypothesis" once for each of the four flaws. It does not
check the content — compare that yourself with the key.)

Useful commands:
```bash
curl -s http://127.0.0.1:8041/nginx_status | sed -n 3p        # accepts handled requests
curl -s 127.0.0.1:8040/health                                   # pid, profiler mode
ps -o rss= -p <PID>                                             # RSS in KB
```
Only after filling in all four sections open `solutions/ex16_answers.md`.
