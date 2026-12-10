"""The development stack's runner: the labels bootstrap writes for it, each
naming exec's image by its digest, and its registration at Forgejo."""

from __future__ import annotations

import json

import pytest

from bootstrap import runners

EXEC = "localhost:5000/uniconhq/primitive-exec@sha256:" + "a" * 64


SMALL = runners.Spec(memory_mb=2900, cores=2, disk_gb=3)


def test_the_exec_runners_labels_each_name_exec_and_say_it_is_ours() -> None:
    written = runners.labels(EXEC, SMALL)

    assert written.keys() == {"DEV_RUNNER_EXEC_LABELS"}
    found = json.loads(written["DEV_RUNNER_EXEC_LABELS"])
    assert found[0] == f"mem-1gb:docker://{EXEC}"
    assert f"ours:docker://{EXEC}" in found
    assert all(label.endswith(f":docker://{EXEC}") for label in found)


def test_an_exec_image_not_named_by_its_digest_is_refused() -> None:
    with pytest.raises(ValueError, match="not named by its digest"):
        runners.labels("localhost:5000/uniconhq/primitive-exec:dev", SMALL)


def test_a_runner_is_relabelled_when_its_labels_differ_from_the_last_run() -> None:
    before = runners.labels(EXEC, SMALL)
    after = runners.labels(EXEC.replace("a" * 64, "b" * 64), SMALL)

    assert runners.relabelled(before, before) == set()
    assert runners.relabelled({}, before) == {"runner-exec"}
    assert runners.relabelled(before, after) == {"runner-exec"}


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
