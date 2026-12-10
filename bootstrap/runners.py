"""The development stack's runner: compose.dev.yaml runs one exec runner on
this machine's Docker, which takes every job. Bootstrap registers it at
Forgejo as an instance runner and writes its id and token to .env, and
writes its labels, every one naming exec's image by its digest, since a job
runs in the image its runner's label names.

The labels say what the machine is, as a grading machine's setup writes
them: `mem-<n>gb`, `cores-<n>` and `disk-<n>gb` for every whole amount up
to what Docker's machine has, measured with `docker info` and `df` on
Docker's data root, the owner `ours`, and one label only for showing, the
exact figures (`spec-mem<n>mb-cores<n>-disk<n>gb`), from the setup script's
table (`machine/setup.py`). Forge holds the same table
(`forge/domain/machines.py`).
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from bootstrap.forgejo import Forgejo, ForgejoError
from bootstrap.images import is_by_digest


def _setup_script() -> Any:
    """machine/setup.py, whose label table the dev runner's labels come
    from, so there is one in this repo."""
    path = Path(__file__).resolve().parents[1] / "machine" / "setup.py"
    found = importlib.util.spec_from_file_location("machine_setup", path)
    assert found is not None and found.loader is not None
    module = importlib.util.module_from_spec(found)
    sys.modules["machine_setup"] = module
    found.loader.exec_module(module)
    return module


SETUP = _setup_script()
Spec = SETUP.Spec
RUNNERS_PATH = "/admin/actions/runners"
OURS = "ours"


def labels(exec_image: str, spec: Any) -> dict[str, str]:
    """DEV_RUNNER_EXEC_LABELS, a JSON list the runner's config takes as it
    is."""
    if not is_by_digest(exec_image):
        raise ValueError(f"the exec image {exec_image} is not named by its digest")
    names = SETUP.label_names(spec, OURS)
    return {
        "DEV_RUNNER_EXEC_LABELS": json.dumps(
            [f"{name}:docker://{exec_image}" for name in names]
        )
    }


def measured(exec_image: str) -> Any:
    """What Docker's machine has: its memory less setup's `SYSTEM_MB`, its CPUs,
    and the free space under its data root, read from inside the machine
    with exec's image, since Docker Desktop keeps it in a VM."""
    info = json.loads(_docker("info", "--format", "{{json .}}"))
    root = info["DockerRootDir"]
    free = _docker(
        "run",
        "--rm",
        "--entrypoint",
        "df",
        "-v",
        f"{root}:/root-dir:ro",
        exec_image,
        "-Pk",
        "/root-dir",
    )
    free_kb = int(free.splitlines()[-1].split()[3])
    return Spec(
        memory_mb=info["MemTotal"] // 2**20 - SETUP.SYSTEM_MB,
        cores=info["NCPU"],
        disk_gb=free_kb // 2**20,
    )


def _docker(*arguments: str) -> str:
    return subprocess.run(
        ["docker", *arguments], check=True, capture_output=True, text=True
    ).stdout


def relabelled(before: dict[str, str], after: dict[str, str]) -> set[str]:
    """The runner service, when its labels differ between two sets of .env
    values."""
    key = "DEV_RUNNER_EXEC_LABELS"
    return {"runner-exec"} if before.get(key) != after.get(key) else set()


def registered(forgejo: Forgejo, token: str) -> set[str]:
    """The id of every instance runner Forgejo knows."""
    status, body = forgejo.api("GET", RUNNERS_PATH, token=token)
    if status != 200:
        raise ForgejoError(f"listing the runners: Forgejo answered {status}")
    return {str(runner["uuid"]) for runner in body}


def register(forgejo: Forgejo, token: str, name: str) -> tuple[str, str]:
    """Register an instance runner named `name`: its id and its token."""
    status, body = forgejo.api("POST", RUNNERS_PATH, token=token, body={"name": name})
    if status != 201:
        raise ForgejoError(f"registering the runner {name}: Forgejo answered {status}")
    return str(body["uuid"]), str(body["token"])
