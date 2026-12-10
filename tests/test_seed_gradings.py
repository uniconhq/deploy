from datetime import timedelta
from typing import Any, cast

import pytest

import devseed
from devseed import all_graded


class Entrant:
    """Answers each submission's grading from a list, one status a look,
    keeping the last."""

    def __init__(self, statuses: dict[str, list[str]]) -> None:
        self.statuses = statuses

    def get(self, path: str) -> dict[str, Any]:
        left = self.statuses[path.rsplit("/", 1)[1]]
        return {"grading": {"status": left.pop(0) if len(left) > 1 else left[0]}}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(devseed, "GRADINGS_POLL", 0)


def test_waits_for_every_grading_together() -> None:
    callers = cast(
        Any,
        {
            "bob": Entrant({"1": ["queued", "grading", "accepted"]}),
            "carol": Entrant({"2": ["accepted"], "3": ["delayed", "wrong_answer"]}),
        },
    )
    sent = [("bob", "t", 1), ("carol", "t", 2), ("carol", "t", 3)]

    gradings = all_graded(callers, sent)

    assert [g["status"] for g in gradings] == ["accepted", "accepted", "wrong_answer"]


def test_a_grading_still_going_after_the_wait_fails_the_seed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(devseed, "GRADINGS_WAIT", timedelta(0))
    callers = cast(Any, {"bob": Entrant({"1": ["accepted"], "2": ["grading"]})})

    with pytest.raises(AssertionError, match="1 of 2 gradings"):
        all_graded(callers, [("bob", "t", 1), ("bob", "t", 2)])
