"""One run over its memory limit, graded on the running compose stack in
the same exec step as runs that pass, through a pipeline the forge builds,
on a grading machine.

An organiser makes an org, a contest and a task on its own copy of
`judgekit/classic@v1` through the API: four runs of an entrant's C
program, each reading two numbers to add and how many megabytes to hold
first. Three hold nothing; one holds 512 MB under the task's 64 MB. The
entrant submits the program.
The run over its memory ends `memory_limit`, and the other three are still
compared with their answers and accepted: the kernel killing a process in
one box neither fails the step nor stops the runs beside it.

That holds on a grading machine whose cgroup tree counts a kill only in
the group it happened in (`memory_localevents`, which the setup script
mounts it with). Without it, the step container's own `memory.events`
counts the box's kill and Docker marks the container OOM-killed. The test
needs a grading machine with
exec's shape, so, like the escape test, it is skipped unless
`UNICON_E2E_ESCAPE` is set, besides `UNICON_E2E_URL`. It is skipped too
when `UNICON_E2E_SHARED_KILLS` says the machine counts kills up the tree,
as the stand-in grading machine in a container does: its cgroup namespace
is private, so it cannot remount the tree with `memory_localevents`.
"""

from __future__ import annotations

import os
import secrets
from typing import Any

import pytest
from playwright.sync_api import Browser

from tests.e2e.api import (
    ENDED,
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

pytestmark = [
    needs_stack,
    pytest.mark.skipif(
        not os.environ.get("UNICON_E2E_ESCAPE"),
        reason="UNICON_E2E_ESCAPE says no grading machine with exec's shape is up",
    ),
    pytest.mark.skipif(
        bool(os.environ.get("UNICON_E2E_SHARED_KILLS")),
        reason=(
            "UNICON_E2E_SHARED_KILLS says the machine counts a box's kill in "
            "the step's cgroup"
        ),
    ),
]

PROGRAM = b"""\
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void) {
    long a, b, megabytes;
    FILE *input = fopen("/data/input", "r");
    if (input == NULL) return 1;
    if (fscanf(input, "%ld %ld %ld", &a, &b, &megabytes) != 3) return 1;
    for (long i = 0; i < megabytes; i++) {
        char *held = malloc(1 << 20);
        if (held == NULL) return 2;
        memset(held, 1, 1 << 20);
    }
    printf("%ld\\n", a + b);
    return 0;
}
"""
"""Adds two numbers after holding as many megabytes as it is told, each
written to so the memory is really taken."""

RUNS = {"1": (1, 2, 0), "2": (3, 4, 0), "3": (5, 6, 512), "4": (7, 8, 0)}
"""Each run's two numbers and the megabytes it holds; run 3 holds eight
times the task's memory limit."""

TASK = """\
name: Sum
inputs:
  code: {entrant: {label: Your solution, max_size: 1MB}}
  language: c
  time_limit: 5
  memory_limit: 64
runs:
  - {input: tests/1.in, answer: tests/1.ans}
  - {input: tests/2.in, answer: tests/2.ans}
  - {input: tests/3.in, answer: tests/3.ans}
  - {input: tests/4.in, answer: tests/4.ans}
scoring:
  values:
    solved: {block: sum, over: {runs: all}, of: {run: [all, score]}}
  show:
    always:
      values: [solved]
      runs:
        - {of: all, fields: [input, answer, verdict, ended, score, time_ms, memory_kb]}
submissions: {max: 50, rate: {count: 1, per: 5}}
"""


def task_files() -> dict[str, str]:
    files = {"statement.md": "# Sum\n\nAdd two numbers.\n"}
    for name, (a, b, megabytes) in RUNS.items():
        files[f"tests/{name}.in"] = f"{a} {b} {megabytes}\n"
        files[f"tests/{name}.ans"] = f"{a + b}\n"
    return files


def test_a_run_over_its_memory_ends_alone(browser: Browser) -> None:
    suffix = secrets.token_hex(3)
    org = f"mem{suffix}"
    organiser = Caller(browser, f"memorg{suffix}")
    entrant = Caller(browser, f"ment{suffix}")

    organiser.send("POST", "/orgs", {"name": org})
    contest = f"/orgs/{org}/contests/memory"
    organiser.send("POST", f"/orgs/{org}/contests", {"name": "memory"})
    organiser.send("POST", f"{contest}/tasks", {"name": "sum"})
    write_contest(organiser, contest, contest_yaml("Memory", "sum", "draft"))
    task = f"{contest}/tasks/sum"
    workflow = publish_classic(organiser, org)
    save_task(organiser, task, f"workflow: {workflow}\n{TASK}", task_files())
    open_once_published(organiser, contest, contest_yaml("Memory", "sum", "published"))
    let_in(organiser, entrant, contest)

    number = submit(entrant, task, "sum.c", PROGRAM)
    grading = graded(entrant, task, number)

    assert grading["status"] == "graded", grading

    def score_of(run: dict[str, Any]) -> str | None:
        found = next(
            (item["number"] for item in run["reports"] if item["title"] == "score"),
            None,
        )
        return None if found is None else str(found)

    def ended(run: dict[str, Any]) -> tuple[str | None, str, str | None]:
        outcomes = outcomes_of(run)
        return outcomes.get("verdict"), outcomes[ENDED], score_of(run)

    found = {run["key"]["input"]["file"]: ended(run) for run in grading["runs"]}
    assert found == {
        "tests/1.in": ("accepted", "finished", "1"),
        "tests/2.in": ("accepted", "finished", "1"),
        "tests/3.in": (None, "memory_limit", None),
        "tests/4.in": ("accepted", "finished", "1"),
    }, grading
