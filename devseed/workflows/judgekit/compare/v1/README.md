# judgekit/compare@v1

Judges one output against the task's answer file, word by word. Both are
split into words on spaces, tabs and new lines, so extra spaces, blank
lines and a missing last new line do not matter, but every word must
match exactly, letter case included.

- A match is `accepted` and scores 1.
- Anything else is `wrong_answer` and scores 0.

Use it as a box after a step that runs the solution, as `alice/two-sum@v1`
does: its `output` is the solution's outbox, and what it printed is
`stdout` in it.
