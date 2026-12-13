"""exec's copy in Forgejo's registry: the name every job pulls it by, its
tag, a copy already there left alone, and a missing one made by crane,
whose container goes whether the copy succeeds or not."""

from __future__ import annotations

import io
import json
import subprocess
import tarfile
from typing import Any

import pytest

from bootstrap import exec_copy
from bootstrap.forgejo import ForgejoError

DIGEST = "sha256:" + "a" * 64
RELEASE = f"ghcr.io/uniconhq/primitive-exec:v5.0.0@{DIGEST}"


def test_jobs_name_the_copy_by_its_digest_on_forgejos_hostname() -> None:
    assert exec_copy.copy_name(RELEASE, "https://forge.example.org") == (
        f"forge.example.org/unicon/primitive-exec@{DIGEST}"
    )
    assert exec_copy.copy_name(RELEASE, "http://forge.localhost:8080") == (
        f"forge.localhost:8080/unicon/primitive-exec@{DIGEST}"
    )


def test_the_copy_is_tagged_with_its_digest() -> None:
    assert exec_copy.tag(RELEASE) == "sha256-" + "a" * 64


class _Forgejo:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def api(self, method: str, path: str, **_: Any) -> tuple[int, Any]:
        self.asked.append(path)
        return 200, {}


def test_a_copy_already_in_forgejo_is_left_alone() -> None:
    forgejo = _Forgejo()

    copied = exec_copy.ensure_copy(None, forgejo, "admin", RELEASE)  # type: ignore[arg-type]

    assert copied is False
    assert forgejo.asked == [
        "/packages/unicon/container/primitive-exec/sha256-" + "a" * 64
    ]


class _Missing:
    """A Forgejo without the copy, which gives a registry token."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def api(self, method: str, path: str, **given: Any) -> tuple[int, Any]:
        self.asked.append((path, given))
        if path == "/v2/token":
            return 200, {"token": "registry-jwt"}
        return 404, {}


class _Compose:
    def address(self, service: str) -> str:
        assert service == "forgejo"
        return "172.18.0.5"


def test_a_missing_copy_is_made_by_crane_with_a_registry_token_in_its_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran: list[tuple[list[str], bytes | None]] = []

    def run(command: list[str], input: bytes | None, **_: Any) -> Any:
        ran.append((command, input))
        out = b"crane-1\n" if command[1] == "create" else b""
        return subprocess.CompletedProcess(command, 0, out, b"")

    monkeypatch.setattr(subprocess, "run", run)
    forgejo = _Missing()

    copied = exec_copy.ensure_copy(_Compose(), forgejo, "admin", RELEASE)  # type: ignore[arg-type]

    assert copied is True
    path, given = forgejo.asked[1]
    assert (path, given["auth"]) == ("/v2/token", ("x-access-token", "admin"))
    assert [command[1] for command, _ in ran] == ["create", "cp", "start", "rm"]
    create = ran[0][0]
    assert create[-4:] == [
        "copy",
        "--insecure",
        RELEASE,
        f"172.18.0.5:3000/unicon/primitive-exec:sha256-{'a' * 64}",
    ]
    assert "registry-jwt" not in " ".join(create)
    with tarfile.open(fileobj=io.BytesIO(ran[1][1] or b"")) as tar:
        config = tar.getmember("docker/config.json")
        assert (config.uid, config.mode) == (exec_copy.CRANE_USER, 0o600)
        held = json.load(tar.extractfile(config))  # type: ignore[arg-type]
    assert held == {"auths": {"172.18.0.5:3000": {"registrytoken": "registry-jwt"}}}


def test_crane_failing_still_removes_its_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran: list[str] = []

    def run(command: list[str], **_: Any) -> Any:
        ran.append(command[1])
        code = 1 if command[1] == "start" else 0
        return subprocess.CompletedProcess(command, code, b"crane-1\n", b"no route")

    monkeypatch.setattr(subprocess, "run", run)

    with pytest.raises(
        ForgejoError, match="docker start for exec's copy exited 1\nno route"
    ):
        exec_copy.ensure_copy(_Compose(), _Missing(), "admin", RELEASE)  # type: ignore[arg-type]

    assert ran == ["create", "cp", "start", "rm"]
