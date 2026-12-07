"""A task's own file that was uploaded, read whole by an entrant's program in
a box on the running compose stack.

An organiser makes an org, a contest and a task on its own copy of
`judgekit/classic@v1` through the API, uploads the one run's input, past
what the page saves inline (256 KiB), through the upload door, and saves
the task naming that upload. The task's repository holds the input as a
large file's pointer. An entrant's Python reads `/data/input` whole and
prints the sum of the numbers in it, which only the file itself gives:
the pointer's text would crash it. The run is accepted.
"""

from __future__ import annotations

import secrets

from playwright.sync_api import Browser

from tests.e2e.api import (
    Caller,
    contest_yaml,
    graded,
    let_in,
    open_once_published,
    outcomes_of,
    publish_classic,
    save_task,
    submit,
    task_upload,
    write_contest,
)
from tests.e2e.stack import needs_stack

pytestmark = [needs_stack]

INLINE_MOST = 256 << 10
"""The most the page saves inline; a larger file is always an upload."""
NUMBERS = [(index * 7919) % 1_000_003 for index in range(50_000)]
INPUT = f"{len(NUMBERS)}\n".encode() + "".join(f"{each}\n" for each in NUMBERS).encode()
PROGRAM = b"""\
count, *numbers = map(int, open("/data/input").read().split())
assert len(numbers) == count
print(sum(numbers))
"""

TASK = """\
name: Sum
inputs:
  code: {entrant: {label: Your solution, max_size: 1MB}}
  language: python
  time_limit: 5
  memory_limit: 256
runs:
  - {input: tests/1.in, answer: tests/1.ans}
scoring:
  values:
    solved: {block: sum, over: {runs: all}, of: {run: [all, score]}}
  show:
    always:
      values: [solved]
      runs:
        - {of: all, fields: [verdict]}
submissions: {max: 50, rate: {count: 1, per: 5}}
"""


def test_an_uploaded_task_file_reaches_the_box_as_itself(browser: Browser) -> None:
    assert len(INPUT) > INLINE_MOST
    suffix = secrets.token_hex(3)
    org = f"tup{suffix}"
    organiser = Caller(browser, f"tuporg{suffix}")
    entrant = Caller(browser, f"tupent{suffix}")

    organiser.send("POST", "/orgs", {"name": org})
    contest = f"/orgs/{org}/contests/data"
    organiser.send("POST", f"/orgs/{org}/contests", {"name": "data"})
    organiser.send("POST", f"{contest}/tasks", {"name": "sum"})
    write_contest(organiser, contest, contest_yaml("Data", "sum", "draft"))
    task = f"{contest}/tasks/sum"
    workflow = publish_classic(organiser, org)
    upload = task_upload(organiser, task, "tests/1.in", INPUT)
    save_task(
        organiser,
        task,
        f"workflow: {workflow}\n{TASK}",
        {
            "statement.md": "# Sum\n\nAdd the numbers.\n",
            "tests/1.ans": f"{sum(NUMBERS)}\n",
        },
        {"tests/1.in": upload},
    )
    stored = organiser.get(f"{task}/files/tests/1.in")
    assert stored["upload"]["size"] == len(INPUT), stored
    open_once_published(organiser, contest, contest_yaml("Data", "sum", "published"))
    let_in(organiser, entrant, contest)

    number = submit(entrant, task, "main.py", PROGRAM)
    grading = graded(entrant, task, number)

    assert grading["status"] == "graded", grading
    (run,) = grading["runs"]
    assert outcomes_of(run) == {"verdict": "accepted"}, grading
