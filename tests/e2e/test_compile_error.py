"""A C++ solution that does not compile, graded on the running compose
stack through a pipeline the forge builds, on the dev runners.

An organiser makes an org, a contest and a task on its own copy of
`judgekit/classic@v1` through the API: two runs, every run and the compile
log shown at once. An entrant submits C++ that names a variable it never declares. exec
compiles it once for the step, in a box of its own, and runs nothing: no
run gets a verdict or a score, the grading says it did not compile, and the
entrant's page says "Did not compile" on the submission's row and shows the
compiler's log, which names the variable, on the submission's own page.
"""

from __future__ import annotations

import re
import secrets

from playwright.sync_api import Browser, expect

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
from tests.e2e.stack import (
    APP,
    create_account,
    needs_stack,
    open_page,
    sign_in,
    status_of,
)

pytestmark = [needs_stack]

PROGRAM = b"""\
#include <fstream>
#include <iostream>

int main() {
    std::ifstream input("/data/input");
    long long a, b;
    input >> a >> b;
    std::cout << a + b + never_declared << "\\n";
}
"""
"""Adds two numbers and a name it never declares, so g++ refuses it."""

TASK = """\
name: Sum
inputs:
  code: {entrant: {label: Your solution, max_size: 1MB}}
  language: cpp
  time_limit: 1
  memory_limit: 256
runs:
  - {input: tests/1.in, answer: tests/1.ans}
  - {input: tests/2.in, answer: tests/2.ans}
scoring:
  values:
    solved: {block: sum, over: {runs: all}, of: {run: [all, score]}}
  show:
    always:
      values: [solved]
      outputs: [log, compiled]
      runs:
        - {of: all, fields: [verdict, ended, score, time_ms, memory_kb]}
submissions: {max: 50, rate: {count: 1, per: 5}}
"""


def task_files() -> dict[str, str]:
    return {
        "statement.md": "# Sum\n\nAdd two numbers.\n",
        "tests/1.in": "1 2\n",
        "tests/1.ans": "3\n",
        "tests/2.in": "3 4\n",
        "tests/2.ans": "7\n",
    }


def test_code_that_does_not_compile_says_so_with_its_log(browser: Browser) -> None:
    suffix = secrets.token_hex(3)
    org = f"cmp{suffix}"
    organiser = Caller(browser, f"cmporg{suffix}")
    entrant_name = f"cmpent{suffix}"
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    sign_in(page, entrant_name, create_account(entrant_name))
    entrant = Caller.of(page)

    organiser.send("POST", "/orgs", {"name": org})
    contest = f"/orgs/{org}/contests/broken"
    organiser.send("POST", f"/orgs/{org}/contests", {"name": "broken"})
    organiser.send("POST", f"{contest}/tasks", {"name": "sum"})
    write_contest(organiser, contest, contest_yaml("Broken", "sum", "draft"))
    task = f"{contest}/tasks/sum"
    workflow = publish_classic(organiser, org)
    save_task(organiser, task, f"workflow: {workflow}\n{TASK}", task_files())
    open_once_published(organiser, contest, contest_yaml("Broken", "sum", "published"))
    let_in(organiser, entrant, contest)

    number = submit(entrant, task, "main.cpp", PROGRAM)
    grading = graded(entrant, task, number)

    assert grading["status"] == "graded", grading
    assert grading["compiled"] == 0, grading
    assert len(grading["runs"]) == 2, grading
    for run in grading["runs"]:
        assert "verdict" not in outcomes_of(run), grading
        assert all(item["title"] != "score" for item in run["reports"]), grading

    open_page(page, f"{APP}/contests/{org}/broken/tasks/sum")
    assert status_of(page, number) == "GRADED"
    row = (
        page.get_by_role("table", name="Your submissions")
        .get_by_role("row")
        .filter(has=page.get_by_role("link", name=f"#{number}", exact=True))
    )
    expect(row).to_contain_text("Did not compile")

    open_page(page, f"{APP}/contests/{org}/broken/tasks/sum?submission={number}")
    page.get_by_role("button", name=re.compile(r"^Show (Compile )?log$")).click()
    expect(page.get_by_label(re.compile(r"^(Compile )?log$"))).to_contain_text(
        "never_declared"
    )
