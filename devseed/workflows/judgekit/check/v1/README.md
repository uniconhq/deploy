# judgekit/check@v1

Judges one output with a checker the task brings. The checker is a
Python folder with `check.py` at its top. It finds the test's `input`,
the entrant's `output` folder, what the solution printed being
`output/stdout`, and the task's `answer` under `/data`, and writes in its
outbox, `/box/out`:

- `verdict`: `accepted` or `wrong_answer`;
- `score`: from 0 to 1.

Use it as a box after a step that runs the solution, as
`judgekit/special@v1` does.
