"""The verdict script judgekit/interactive@v1 ships, in the dev seed's
verdict/: every rule on hand-written facts, as
exec's programs form gives them, and the values it writes in its outbox
for exec's one form.

Its run through both forms, chained on exec's image, is in
primitive-exec's image tests, which read this folder from a deploy
checkout beside them.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from ruamel.yaml import YAML

WORKFLOW = (
    Path(__file__).resolve().parent.parent / "devseed/workflows/judgekit/interactive/v1"
)
VERDICT = WORKFLOW / "verdict"
SIBLINGS = Path(__file__).resolve().parents[2]
"""Where primitive-exec's checkout sits beside deploy's."""


def load_verdict() -> ModuleType:
    spec = importlib.util.spec_from_file_location("verdict", VERDICT / "verdict.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verdict = load_verdict()


def ran(ended: str = "finished", verdict: str | None = None) -> dict[str, Any]:
    """One program's facts, as exec's programs form writes them, with the
    judge's `verdict` among its values when given."""
    facts: dict[str, Any] = {
        "time_ms": 10,
        "memory_kb": 4096,
        "ended": ended,
        "ended_at": 100,
    }
    if verdict is not None:
        facts["values"] = {"verdict": verdict}
    return facts


OK, WRONG = "accepted", "wrong_answer"

CASES = [
    # Rule 3: the judge's accepted.
    ("accepted", ran(), ran(verdict=OK), OK),
    # Rule 1: the judge's wrong answer stands, however the entrant ended.
    ("wrong", ran(), ran(verdict=WRONG), WRONG),
    ("wrong, entrant crashed", ran("crashed"), ran(verdict=WRONG), WRONG),
    ("wrong, entrant over time", ran("time_limit"), ran(verdict=WRONG), WRONG),
    ("judge names a word", ran(), ran(verdict="memory_limit"), "memory_limit"),
    # Rule 2: the entrant's limit or crash.
    ("entrant crashed", ran("crashed"), ran(verdict=OK), "runtime_error"),
    ("entrant over time", ran("time_limit"), ran(verdict=OK), "time_limit"),
    ("entrant over memory", ran("memory_limit"), ran(verdict=OK), "memory_limit"),
    ("entrant over output", ran("output_limit"), ran(verdict=OK), "output_limit"),
]


@pytest.mark.parametrize(
    ("entrant", "judge", "expected"),
    [case[1:] for case in CASES],
    ids=[case[0] for case in CASES],
)
def test_the_rules(
    entrant: dict[str, Any], judge: dict[str, Any], expected: str
) -> None:
    assert verdict.decide(entrant, judge) == expected


def run_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, facts: bytes | None
) -> dict[str, str]:
    """Run `main` as exec does: `facts` as its data, a fresh outbox. Returns
    what it left in its outbox."""
    work, outbox = tmp_path / "run", tmp_path / "out"
    work.mkdir()
    outbox.mkdir()
    if facts is not None:
        (work / "facts").write_bytes(facts)
    monkeypatch.setattr(verdict, "DATA", work)
    monkeypatch.setattr(verdict, "OUTBOX", outbox)
    verdict.main()
    return {path.name: path.read_text() for path in outbox.iterdir()}


def test_an_accepted_run_scores_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    judge = ran() | {"values": {"verdict": OK, "guesses": 10}}
    facts = {"entrant": ran(), "judge": judge}
    written = run_script(tmp_path, monkeypatch, json.dumps(facts).encode())
    assert written == {"verdict": "accepted\n", "score": "1\n"}


def test_any_other_verdict_scores_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts = {"entrant": ran("time_limit"), "judge": ran(verdict=OK)}
    written = run_script(tmp_path, monkeypatch, json.dumps(facts).encode())
    assert written == {"verdict": "time_limit\n", "score": "0\n"}


@pytest.mark.parametrize(
    "facts",
    [
        None,
        b"not json",
        json.dumps({"entrant": ran()}).encode(),
        json.dumps({"entrant": ran(), "judge": ran()}).encode(),
    ],
)
def test_facts_it_cannot_read_end_it_with_an_error_and_no_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, facts: bytes | None
) -> None:
    """exec then gives the script's `values_error`, and the run ends there."""
    with pytest.raises((OSError, ValueError, KeyError)):
        run_script(tmp_path, monkeypatch, facts)
    assert list((tmp_path / "out").iterdir()) == []


def test_every_ending_of_the_programs_form_is_a_verdict() -> None:
    """Each way a program may end besides `finished`, as the sibling exec
    checkout's programs form names them, is a verdict: a limit by its name,
    a crash `runtime_error`."""
    exec_yaml = SIBLINGS / "primitive-exec" / "primitive.yaml"
    if not exec_yaml.is_file():
        pytest.skip("no primitive-exec checkout beside deploy")
    declared = YAML(typ="safe").load(exec_yaml)
    programs = declared["forms"]["programs"]
    ended = list(programs["inputs"]["programs"]["outputs"]["ended"]["outcomes"])
    assert ended[0] == "finished"
    words = {name: verdict.word({"ended": name}) for name in ended[1:]}
    assert words == {
        "time_limit": "time_limit",
        "memory_limit": "memory_limit",
        "output_limit": "output_limit",
        "crashed": "runtime_error",
    }


def test_the_manifest_declares_the_verdict_and_the_score() -> None:
    """The verdict is an outcome listing every word the rules give: the
    judge's two and the entrant's limits and crash."""
    assert YAML(typ="safe").load(VERDICT / "program.yaml") == {
        "values": {
            "verdict": {
                "type": "outcome",
                "outcomes": {
                    "accepted": "green",
                    "wrong_answer": "red",
                    "time_limit": "amber",
                    "memory_limit": "amber",
                    "output_limit": "amber",
                    "runtime_error": "red",
                },
            },
            "score": {"better": "higher", "at_least": 0, "at_most": 1},
        }
    }


def test_the_workflow_links_an_entrant_and_a_judge_and_hands_on_the_facts() -> None:
    workflow = YAML(typ="safe").load(WORKFLOW / "request.yaml")
    assert "test" not in workflow
    steps = {step["id"]: step for step in workflow["steps"]}
    assert list(steps) == ["game", "decide"]
    game = steps["game"]
    assert game["use"] == "unicon/exec"
    programs = game["with"]["programs"]
    assert set(programs) == {"entrant", "judge"}
    assert game["with"]["links"] == ["entrant -> judge", "judge -> entrant"]
    assert programs["entrant"]["program"] == ["${{ inputs.code }}"]
    assert programs["entrant"]["language"] == "${{ inputs.language }}"
    assert programs["judge"]["program"] == ["${{ inputs.judge }}"]
    assert programs["judge"]["language"] == "${{ inputs.judge_language }}"
    assert "manifest" not in programs["entrant"]
    assert "manifest" in programs["judge"]
    decide = steps["decide"]
    assert decide["use"] == "unicon/exec"
    assert decide["with"]["program"] == ["${{ workflow.verdict/ }}"]
    assert decide["with"]["language"] == "python"
    assert decide["with"]["manifest"] == "${{ workflow.verdict/program.yaml }}"
    assert decide["with"]["data"] == {"facts": "${{ steps.game.facts }}"}
    outputs = workflow["outputs"]
    assert outputs["verdict"]["from"] == "${{ steps.decide.verdict }}"
    assert outputs["score"]["from"] == "${{ steps.decide.score }}"
    assert outputs["time_ms"]["from"] == "${{ steps.game.entrant.time_ms }}"
    assert outputs["memory_kb"]["from"] == "${{ steps.game.entrant.memory_kb }}"
    assert outputs["ended"]["from"] == "${{ steps.game.entrant.ended }}"
    assert outputs["log"]["from"] == "${{ steps.game.entrant.log }}"


def test_the_script_has_no_dependency() -> None:
    source = (VERDICT / "verdict.py").read_text()
    imports = {
        line.split()[1]
        for line in source.splitlines()
        if line.startswith(("import ", "from "))
    }
    assert imports <= {"json", "pathlib", "typing"}
