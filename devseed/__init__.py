"""What the development stack is seeded with, made through the API as each
person would make it, every submission graded by the real grading machine.

Five people:

- alice, admin of `riverside`, the Riverside Coding Club, who runs its
  contests and writes `riverside/standard` and `riverside/coins`;
- dan, a manager of `riverside` and admin of `judgekit`, an org that
  publishes judging workflows anyone may build on, who also keeps
  `dan/round-trip` of his own;
- bob, carol and erin, entrants: each alone in Spring Open 2026, and in
  Summer Relay 2026 bob and carol as the team "Bob & Carol" and erin alone.

The workflows use each other's versions as steps:

- `judgekit/classic@v1`, an entrant's program compiled and run on one
  input by `unicon/exec`, its output compared word by word with the
  answer by a diff script of its own;
- `judgekit/interactive@v1`, an entrant's program run beside the task's
  judge by `unicon/exec`, and a verdict script of its own;
- `judgekit/check@v1`, a checker the task brings, compiled and run by
  `unicon/exec`;
- `judgekit/special@v1`, a run judged by a checker: the solution run by
  `unicon/exec`, and `judgekit/check@v1` as a box;
- `judgekit/compare@v1`, an output matched word by word with the answer
  file by a compare program of its own, run by `unicon/exec`;
- `judgekit/harness@v1`, an entrant's function compiled with the task's
  harness, which holds main and scores it, run by `unicon/exec` as one
  program of two items;
- `judgekit/detect@v1`, a Python or C++ solution whose language a detect
  script of its own finds from its code, run by `unicon/exec` and judged
  by `judgekit/compare@v1` as a box;
- `alice/two-sum@v1`, alice's own: the solution run by `unicon/exec`,
  and `judgekit/compare@v1` as a box;
- `riverside/standard@v1`: `judgekit/classic@v1`
  under the club's limits;
- `riverside/coins@v1`: the solution and then a checker of its own, both
  run by `unicon/exec`, the checker given a 2 MB table,
  `data/fewest.bin`, uploaded into the draft, as its answer, which it
  reads with numpy, a package of the workflow's own; its draft is
  ahead of v1 by a checker that says why, as a `message` output;
- `dan/round-trip@v1`: `judgekit/classic@v1` twice, once each way;
- `bob/practice@v1`: `judgekit/classic@v1` under bob's own limits, used by
  no task.

Three contests, all riverside's:

- Spring Open 2026, which started three hours before the seed and is
  closed by it, with results released: Sum of Two on judgekit/classic@v1,
  Grid Islands on riverside/standard@v1 with two subtasks and its points
  on release,
  Making Change on riverside/coins@v1, whose check shows its entrants
  can't import the checker's numpy, due once bob's submission is in,
  so carol's and erin's a minute later are late, and Guess the Number on
  judgekit/interactive@v1, where carol's second try, after her solve,
  runs past its time limit and so moves no board. Two
  leaderboards: ICPC standings and points. A question bob asked, answered
  in public, and an announcement.
- Summer Relay 2026, running: Closest Pair on judgekit/special@v1, whose
  checker gives part of a test's points to a pair that is close but not
  closest, Two Sum on alice/two-sum@v1, where erin's solution misses a
  pair of equal numbers, Round Trip on dan/round-trip@v1, and four sums on
  judgekit/classic@v1, each naming its toolchain or its packages: Array Sum
  with numpy, Java Sum on Java 25, Kotlin Sum with JUnit 5 from Maven
  Central and TypeScript Sum with chai from npm, and Function Sum on
  judgekit/harness@v1, where erin's function is wrong for large numbers.
  A relay points board, two
  more days on Round Trip for erin, and a question from her not yet
  answered.
- Autumn Open 2026, a draft with one task not written yet, Either Sum
  on judgekit/detect@v1, whose entrants have docopt, built from its
  source, and whose checks, one in each language, pass at its save, and
  Keyword Count on judgekit/classic@v1, whose entrants have
  pyahocorasick, built from its C source with the C compiler its lock
  holds, and whose check passes at its save.

The seed's files are beside this module: `workflows/<owner>/<name>/v<n>/`
for each version and `draft/` for what a draft changes after its last
version; `contests/<contest>/tasks/<task>/` for each task's files; each
version's and task's request in its `request.yaml`; and
`programs/<contest>/<task>/<person>-<n>.<ext>` for each submission, sent
in that order.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from devseed import contests
from tests.e2e import api

HERE = Path(__file__).resolve().parent
PEOPLE = ("alice", "bob", "carol", "dan", "erin")
CLUB = "riverside"
KIT = "judgekit"
LANGUAGES = {
    ".c": "c",
    ".cpp": "cpp",
    ".java": "java",
    ".kt": "kotlin",
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".cs": "csharp",
    ".rs": "rust",
    ".R": "r",
    ".rb": "ruby",
}
"""Each seeded program's language, by its file's suffix."""
ON_TIME = "bob"
"""Who sends Spring's late task its first submission, before it is due."""
LATE_BY = timedelta(minutes=1)
"""How long after the due time everyone else's submissions to it are sent."""
GRADINGS_WAIT = timedelta(minutes=30)
"""How long the seed waits for all its gradings to finish."""
GRADINGS_POLL = 5
"""Seconds between looks at the gradings still going."""


@dataclass(frozen=True)
class Workflow:
    """A workflow made by `maker` and owned by `owner`, its versions
    published in order, what its draft changes after them, and any file
    `made` adds to the draft by an upload before v1."""

    maker: str
    owner: str
    name: str
    versions: tuple[str, ...] = ("v1",)
    made: dict[str, Callable[[], bytes]] = field(default_factory=dict)


def fewest_coins() -> bytes:
    """The fewest of coins 1, 7, 10 and 25 for each amount to 1,000,000,
    two bytes each, little-endian, as riverside/coins' checker reads them."""
    fewest = [0] * 1_000_001
    for amount in range(1, len(fewest)):
        fewest[amount] = 1 + min(
            fewest[amount - coin] for coin in (1, 7, 10, 25) if coin <= amount
        )
    return b"".join(count.to_bytes(2, "little") for count in fewest)


WORKFLOWS = (
    Workflow("dan", KIT, "classic"),
    Workflow("dan", KIT, "interactive"),
    Workflow("dan", KIT, "check"),
    Workflow("dan", KIT, "special"),
    Workflow("dan", KIT, "compare"),
    Workflow("dan", KIT, "harness"),
    Workflow("dan", KIT, "detect"),
    Workflow("alice", "alice", "two-sum"),
    Workflow("alice", CLUB, "standard"),
    Workflow("alice", CLUB, "coins", made={"data/fewest.bin": fewest_coins}),
    Workflow("dan", "dan", "round-trip"),
    Workflow("bob", "bob", "practice"),
)
"""In the order they must be published: a box's version before the
workflow that uses it."""


def seed(callers: dict[str, api.Caller], say: Callable[[str], None]) -> None:
    """Everything above, each step as the person who would take it."""
    alice, dan = callers["alice"], callers["dan"]
    say("making the orgs")
    make_orgs(alice, dan)
    say("publishing the workflows")
    for workflow in WORKFLOWS:
        publish(callers[workflow.maker], workflow)
    hold_contests(callers, say)


def hold_contests(callers: dict[str, api.Caller], say: Callable[[str], None]) -> None:
    """The three contests, Spring Open run and closed, once the workflows
    their tasks use are published."""
    alice = callers["alice"]
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    spring_start, relay_start = now - timedelta(hours=3), now - timedelta(hours=1)
    spring_end, relay_end = now + timedelta(hours=2), now + timedelta(days=14)
    say("writing the contests and their tasks")
    write(alice, contests.SPRING, contests.spring("draft", spring_start, spring_end))
    write(alice, contests.RELAY, contests.relay("draft", relay_start, relay_end))
    write(alice, contests.AUTUMN, contests.autumn(now + timedelta(days=60)))
    for contest, tasks in (
        (contests.SPRING, contests.SPRING_TASKS),
        (contests.RELAY, contests.RELAY_TASKS),
        (contests.AUTUMN, contests.AUTUMN_WRITTEN),
    ):
        for task in tasks:
            api.save_task(
                alice,
                task_path(contest, task),
                task_request(contest, task),
                task_files(contest, task),
            )
    say("opening Spring Open and Summer Relay once their tasks are published")
    api.open_once_published(
        alice,
        contest_path(contests.SPRING),
        contests.spring("published", spring_start, spring_end),
    )
    api.open_once_published(
        alice,
        contest_path(contests.RELAY),
        contests.relay("published", relay_start, relay_end),
    )
    say("letting the entrants in")
    spring = contest_path(contests.SPRING)
    for who in ("bob", "carol", "erin"):
        register(callers[who], spring)
    relay = contest_path(contests.RELAY)
    register(callers["bob"], relay, "Bob & Carol")
    callers["bob"].send("POST", f"{relay}/entrants/mine/invites", {"username": "carol"})
    for invite in callers["carol"].get("/me/invites"):
        callers["carol"].send("POST", f"/me/invites/{invite['id']}/accept", {})
    erin = register(callers["erin"], relay, "Erin")
    for contest in (spring, relay):
        approve_everyone(alice, contest)
    alice.send(
        "PUT",
        f"{relay}/organise/entrants/{erin}/extension",
        {"seconds": 2 * 86400, "tasks": ["round-trip"]},
    )
    say("asking and answering")
    threads(callers)
    say("submitting")
    programs = submissions()
    on_time = [p for p in programs if p[2] == contests.LATE_TASK and p[0] == ON_TIME]
    late = [p for p in programs if p[2] == contests.LATE_TASK and p[0] != ON_TIME]
    sent = [submit(callers[p[0]], *p[1:]) for p in on_time]
    due = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=1)
    time.sleep(1)
    api.write_contest(
        alice, spring, contests.spring("published", spring_start, spring_end, due)
    )
    sent += [
        submit(callers[p[0]], *p[1:]) for p in programs if p[2] != contests.LATE_TASK
    ]
    say(f"waiting until {contests.LATE_TASK} is a minute past due")
    time.sleep(max(0.0, (due + LATE_BY - datetime.now(UTC)).total_seconds()))
    sent += [submit(callers[p[0]], *p[1:]) for p in late]
    say(f"waiting for {len(sent)} gradings")
    for (who, task, number), grading in zip(
        sent, all_graded(callers, sent), strict=True
    ):
        say(f"  {who} {task.rsplit('/', 1)[1]} #{number}: {grading['status']}")
    say("closing Spring Open and releasing its results")
    closed = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=1)
    time.sleep(1)
    api.write_contest(
        alice, spring, contests.spring("published", spring_start, closed, due)
    )
    for task in contests.SPRING_TASKS:
        alice.send(
            "POST",
            f"{task_path(contests.SPRING, task)}/results/release",
            {"confirm": True},
        )


def all_graded(
    callers: dict[str, api.Caller], sent: list[tuple[str, str, int]]
) -> list[dict[str, Any]]:
    """Each sent submission's grading, once all have finished."""
    deadline = time.monotonic() + GRADINGS_WAIT.total_seconds()
    found: dict[int, dict[str, Any]] = {}
    while True:
        for index, (who, task, number) in enumerate(sent):
            if index not in found:
                grading = callers[who].get(f"{task}/submissions/{number}")["grading"]
                if grading["status"] not in api.UNFINISHED:
                    found[index] = grading
        if len(found) == len(sent):
            return [found[index] for index in range(len(sent))]
        if time.monotonic() >= deadline:
            raise AssertionError(
                f"{len(sent) - len(found)} of {len(sent)} gradings were not done in "
                f"{GRADINGS_WAIT}"
            )
        time.sleep(GRADINGS_POLL)


def make_orgs(alice: api.Caller, dan: api.Caller) -> None:
    alice.send("POST", "/orgs", {"name": CLUB})
    alice.send(
        "PATCH",
        f"/orgs/{CLUB}",
        {
            "display_name": "Riverside Coding Club",
            "description": "Weekly practice and two opens a year.",
        },
    )
    dan.send("POST", "/orgs", {"name": KIT})
    dan.send(
        "PATCH",
        f"/orgs/{KIT}",
        {
            "display_name": "Judge Kit",
            "description": "Judging workflows to build on: checkers and judges.",
        },
    )
    alice.send("POST", f"/orgs/{CLUB}/roles", {"username": "dan", "role": "manager"})


def publish(maker: api.Caller, workflow: Workflow) -> None:
    """Make the workflow, publish each version from its folder, and save
    what its draft changes after them."""
    path = f"/workflows/{workflow.owner}/{workflow.name}"
    folder = HERE / "workflows" / workflow.owner / workflow.name
    maker.send("POST", "/workflows", {"owner": workflow.owner, "name": workflow.name})
    uploads = {
        name: upload(maker, path, name, make()) for name, make in workflow.made.items()
    }
    for number, version in enumerate(workflow.versions):
        api.save_draft(maker, path, folder / version, uploads if number == 0 else {})
        maker.send("POST", f"{path}/versions", {"version": version})
    if (folder / "draft").is_dir():
        api.save_draft(maker, path, folder / "draft", {})


def upload(maker: api.Caller, path: str, name: str, content: bytes) -> str:
    """Upload `content` for the draft's file `name`; the upload's id."""
    slot = maker.send(
        "POST",
        f"{path}/uploads",
        {
            "path": name,
            "size": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        },
    )
    api.put_upload(maker, slot, content)
    maker.send("POST", f"{path}/uploads/{slot['id']}/complete", {})
    return str(slot["id"])


def write(alice: api.Caller, contest: str, settings: str) -> None:
    """Make the contest and its tasks, and write its settings."""
    alice.send("POST", f"/orgs/{CLUB}/contests", {"name": contest})
    for task in contests_tasks(contest):
        alice.send("POST", f"{contest_path(contest)}/tasks", {"name": task})
    api.write_contest(alice, contest_path(contest), settings)


def contests_tasks(contest: str) -> tuple[str, ...]:
    return {
        contests.SPRING: contests.SPRING_TASKS,
        contests.RELAY: contests.RELAY_TASKS,
        contests.AUTUMN: contests.AUTUMN_TASKS,
    }[contest]


def register(entrant: api.Caller, contest: str, name: str | None = None) -> str:
    """Register the caller, under `name` where entrants are teams; the new
    entrant's id."""
    made = entrant.send("POST", f"{contest}/entrants", {"name": name} if name else {})
    return str(made["id"])


def approve_everyone(organiser: api.Caller, contest: str) -> None:
    for row in api.entrant_rows(organiser, contest):
        if row.get("status") == "pending":
            organiser.send(
                "POST", f"{contest}/organise/entrants/{row['id']}/approve", {}
            )


def threads(callers: dict[str, api.Caller]) -> None:
    """Bob's question on Grid Islands, answered for everyone; an
    announcement; and erin's question on Closest Pair, waiting."""
    spring, relay = contest_path(contests.SPRING), contest_path(contests.RELAY)
    asked = callers["bob"].send(
        "POST",
        f"{spring}/questions",
        {
            "title": "Diagonal land",
            "body": "Are two land cells that touch only at a corner the same island?",
            "task": "islands",
        },
    )
    callers["alice"].send(
        "POST",
        f"{spring}/clarifications/{asked['asker']}/{asked['number']}/announcement",
        {
            "title": "Grid Islands: corners do not join",
            "body": "Cells that touch only at a corner are separate islands.",
        },
    )
    callers["alice"].send(
        "POST",
        f"{spring}/announcements",
        {
            "title": "Results after the close",
            "body": "Grid Islands' points are shown once we release the results.",
        },
    )
    callers["erin"].send(
        "POST",
        f"{relay}/questions",
        {
            "title": "Same number twice?",
            "body": "If k is 10 and 5 appears once, may I print its place twice?",
            "task": "pairs",
        },
    )


def submissions() -> list[tuple[str, str, str, Path]]:
    """Each program under `programs/`, as who sends it to which task: in
    each contest and task, everyone's first before anyone's second."""
    found: list[tuple[str, str, str, Path]] = []
    for contest in sorted((HERE / "programs").iterdir()):
        for task in sorted(contest.iterdir()):
            programs = sorted(task.iterdir(), key=lambda p: (attempt(p), p.name))
            found += [
                (p.stem.rsplit("-", 1)[0], contest.name, task.name, p) for p in programs
            ]
    return found


def attempt(program: Path) -> int:
    return int(program.stem.rsplit("-", 1)[1])


def submit(
    entrant: api.Caller, contest: str, task: str, program: Path
) -> tuple[str, str, int]:
    who = program.stem.rsplit("-", 1)[0]
    path = task_path(contest, task)
    number = api.submit(
        entrant,
        path,
        program.name,
        program.read_bytes(),
        values={"language": LANGUAGES[program.suffix]},
    )
    return who, path, number


def task_files(contest: str, task: str) -> dict[str, str]:
    """The task's files but its request."""
    return {
        name: file.read_text(encoding="utf-8")
        for name, file in api.files_of(task_folder(contest, task)).items()
        if name != api.REQUEST_FILE
    }


def task_request(contest: str, task: str) -> str:
    """The task's request, as YAML."""
    return (task_folder(contest, task) / api.REQUEST_FILE).read_text(encoding="utf-8")


def task_folder(contest: str, task: str) -> Path:
    return HERE / "contests" / contest / "tasks" / task


def contest_path(contest: str) -> str:
    return f"/orgs/{CLUB}/contests/{contest}"


def task_path(contest: str, task: str) -> str:
    return f"{contest_path(contest)}/tasks/{task}"
