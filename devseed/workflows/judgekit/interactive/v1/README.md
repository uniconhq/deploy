# judgekit/interactive@v1

One run of an entrant's program against the task's judge. `request.yaml`
runs them as two `unicon/exec` steps, `entrant` and `judge`, linked both
ways, so they run side by side, and then compiles and runs
`verdict/verdict.py`, given `verdict/program.yaml` as its manifest and
each step's `facts` as its data, at `/data/entrant` and `/data/judge`.
Its `verdict` and `score` are the run's. Each step compiles its sources
once, before any run, from the machine's cache when it can; the save
checks that the judge and `verdict/` compile.

**The pipes.** The two talk through files under `/pipes`, never standard
input or output. The entrant writes its lines to `/pipes/to_judge` and
reads the judge's from `/pipes/from_judge`; the judge reads the entrant's
from `/pipes/from_entrant` and writes its own to `/pipes/to_entrant`.
Opening a pipe never waits, so they may open them in any order. Each line
should be flushed as it is written.

**The judge** is the task's program, with its `program.yaml` as
`judge_manifest` and the test's input as its data, at `/data/input`. It
writes its `verdict`, `accepted` or `wrong_answer`, in its outbox,
`/box/out`, and its manifest declares it as an outcome of those two words.
It must finish cleanly whatever the entrant does: a judge that does not
finish, or whose values do not hold, gives a `values_error` and the run
ends there, with no verdict. So it judges an entrant that leaves, an end
of input or a line that is not an answer, as `wrong_answer`, and catches
a write to an entrant that has gone: a native judge ignores `SIGPIPE` and
checks its writes, and in Python or Java the write raises an error. Its
time limit should be longer than the entrant's, so the entrant's wall
clock runs out first when both wait to read. An entrant that goes over a
limit stops the judge, so that run too ends with the judge's
`values_error`, and its `ended` says which limit. A Python judge that
writes its pipe unbuffered needs nothing more, as Guess the Number's
judge shows:
`devseed/contests/spring-open-2026/tasks/guess-the-number/judge/judge.py`.

**The verdict,** in this order:

1. The judge's verdict stands when it is not `accepted`, whichever program
   ended first.
2. Otherwise a limit the entrant broke, by its name, or `runtime_error`
   for its crash.
3. Otherwise the judge's `accepted`.

The score is 1 for `accepted` and 0 otherwise. Code that does not compile
ends every run there, and neither program runs.

The run reports its `verdict` and `score`, the entrant's time, memory and
how it ended, and the entrant's compile log, the same for every run.

The rules are tested in `tests/test_interactive_verdict.py` on hand-written
facts, and through both forms of exec on its image in
`primitive-exec`'s image tests.
