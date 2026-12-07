# judgekit/harness@v1

Judges an entrant who writes a function, not a whole program. The task
brings a harness: code that holds `main`, reads the test's input from
`/data/input`, calls the entrant's function and writes in its outbox,
`/box/out`:

- `verdict`: `accepted` or `wrong_answer`;
- `score`: from 0 to 1.

exec puts the harness and the entrant's code in one folder, so the two may
not hold a file of the same name, and compiles them together, starting
from the task's `entry`, the harness's file that holds `main`. The
entrant's code runs inside the harness, so its values are self-reported.
A run that does not finish, the function crashing or running out of time,
has no values, and its `ended` says how it ended.
