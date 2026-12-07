"""An entrant's file past 16 MiB, the most any other request to the proxy may
carry, sent through the upload door on the running compose stack and graded.

An organiser makes an org, a contest and a task on its own copy of
`judgekit/classic@v1` through the API, whose solution may be 32 MB. An
entrant uploads a Python solution just past 16 MiB, nearly all of it one
comment, through the door the slot names: the proxy puts it through to the
forge's large-file store, the store holds it, and the submission made of it
is graded on the dev runners and accepted, so the job had its bytes.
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
    write_contest,
)
from tests.e2e.stack import needs_stack

pytestmark = [needs_stack]

SERVERS_LIMIT = 16 << 20
"""`client_max_body_size` for every request to the app's server but an upload."""
PROGRAM = (
    b"# "
    + b"x" * SERVERS_LIMIT
    + b"\na, b = map(int, open('/data/input').read().split())\nprint(a + b)\n"
)

TASK = """\
name: Sum
inputs:
  code: {entrant: {label: Your solution, max_size: 32MB}}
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

FILES = {
    "statement.md": "# Sum\n\nAdd two numbers.\n",
    "tests/1.in": "1 2\n",
    "tests/1.ans": "3\n",
}


def test_an_entrants_file_past_16_mib_goes_through_the_door_and_is_graded(
    browser: Browser,
) -> None:
    assert len(PROGRAM) > SERVERS_LIMIT
    suffix = secrets.token_hex(3)
    org = f"big{suffix}"
    organiser = Caller(browser, f"bigorg{suffix}")
    entrant = Caller(browser, f"bigent{suffix}")

    organiser.send("POST", "/orgs", {"name": org})
    contest = f"/orgs/{org}/contests/big"
    organiser.send("POST", f"/orgs/{org}/contests", {"name": "big"})
    organiser.send("POST", f"{contest}/tasks", {"name": "sum"})
    write_contest(organiser, contest, contest_yaml("Big", "sum", "draft"))
    task = f"{contest}/tasks/sum"
    workflow = publish_classic(organiser, org)
    save_task(organiser, task, f"workflow: {workflow}\n{TASK}", FILES)
    open_once_published(organiser, contest, contest_yaml("Big", "sum", "published"))
    let_in(organiser, entrant, contest)

    number = submit(entrant, task, "main.py", PROGRAM)
    grading = graded(entrant, task, number)

    assert grading["status"] == "graded", grading
    (run,) = grading["runs"]
    assert outcomes_of(run) == {"verdict": "accepted"}, grading
