"""The development stack's runners: the labels bootstrap writes for them, each
naming exec's image by its digest, and their registration at Forgejo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bootstrap import runners

DEPLOY = Path(__file__).resolve().parent.parent
EXEC = "localhost:5000/uniconhq/primitive-exec@sha256:" + "a" * 64


def test_the_exec_runner_takes_every_slot_size_and_base_its_own_label() -> None:
    written = runners.labels(EXEC, DEPLOY / "machine" / "slots.json")

    assert json.loads(written["DEV_RUNNER_BASE_LABELS"]) == [
        f"unicon-base:docker://{EXEC}"
    ]
    assert json.loads(written["DEV_RUNNER_EXEC_LABELS"]) == [
        f"unicon-exec-small:docker://{EXEC}",
        f"unicon-exec-big:docker://{EXEC}",
    ]


def test_an_exec_image_not_named_by_its_digest_is_refused() -> None:
    with pytest.raises(ValueError, match="not named by its digest"):
        runners.labels(
            "localhost:5000/uniconhq/primitive-exec:dev",
            DEPLOY / "machine" / "slots.json",
        )


def test_a_runner_is_relabelled_when_its_labels_differ_from_the_last_run() -> None:
    before = runners.labels(EXEC, DEPLOY / "machine" / "slots.json")
    after = runners.labels(
        EXEC.replace("a" * 64, "b" * 64), DEPLOY / "machine" / "slots.json"
    )

    assert runners.relabelled(before, before) == set()
    assert runners.relabelled({}, before) == {"runner-base", "runner-exec"}
    assert runners.relabelled(
        before, {**before, "DEV_RUNNER_EXEC_LABELS": after["DEV_RUNNER_EXEC_LABELS"]}
    ) == {"runner-exec"}


class _Forgejo:
    def __init__(self) -> None:
        self.runners: list[dict[str, str]] = []

    def api(
        self, method: str, path: str, *, token: str, body: object = None
    ) -> tuple[int, object]:
        assert path == runners.RUNNERS_PATH
        if method == "GET":
            return 200, self.runners
        assert isinstance(body, dict)
        made = {"uuid": f"id-{len(self.runners)}", "token": "t", "name": body["name"]}
        self.runners.append(made)
        return 201, made


def test_a_registered_runner_is_listed() -> None:
    forgejo = _Forgejo()

    made = runners.register(forgejo, "admin", "dev-exec")  # type: ignore[arg-type]

    assert made == ("id-0", "t")
    assert runners.registered(forgejo, "admin") == {"id-0"}  # type: ignore[arg-type]
