"""exec's copy in Forgejo's own container registry, the image every job
runs in.

exec is released to ghcr.io, which a grading machine behind its wall does
not reach. So each run copies the exec the image manifest names
(images.py) into Forgejo's registry as `unicon/primitive-exec`, keeping
its digest, and every job names that copy on Forgejo's own hostname, the
one machines reach (proxy/nginx.conf), and pulls it with its own token.
A new exec reaches every machine with its first job.

crane copies it, every platform with the digest kept, on this machine's
network, which reaches both the manifest's registry and Forgejo's address
on the compose network, since Forgejo publishes no port. Its credential is
a registry token Forgejo gives for the admin token, handed to crane in its
config file, since the token endpoint Forgejo names is on its public URL,
which this machine may not reach. The copy is tagged with its digest:
Forgejo's cleanup removes a manifest no tag holds.
"""

from __future__ import annotations

import io
import json
import subprocess
import tarfile
from urllib.parse import urlparse

from bootstrap.compose import Compose
from bootstrap.forgejo import GIT_INSIDE_THE_CONTAINER, Forgejo, ForgejoError
from bootstrap.platform_repos import PLATFORM_ORG

CRANE = (
    "gcr.io/go-containerregistry/crane:v0.22.1"
    "@sha256:1f968817b95790bed063f71175aa6b8ff879fa17064020415f3e18bb6e6a36e1"
)
CRANE_USER = 65532
NAME = "primitive-exec"
REPOSITORY = f"{PLATFORM_ORG}/{NAME}"


def tag(source: str) -> str:
    """The copy's tag: its digest, as a tag may be written."""
    return source.rpartition("@")[2].replace(":", "-")


def copy_name(source: str, forge_url: str) -> str:
    """UNICON_EXEC_IMAGE: the copy by its digest, on Forgejo's hostname."""
    digest = source.rpartition("@")[2]
    return f"{urlparse(forge_url).netloc}/{REPOSITORY}@{digest}"


def ensure_copy(compose: Compose, forgejo: Forgejo, token: str, source: str) -> bool:
    """Copy `source` into Forgejo unless it is there. True when copied."""
    version = f"/packages/{PLATFORM_ORG}/container/{NAME}/{tag(source)}"
    status, _ = forgejo.api("GET", version, token=token)
    if status == 200:
        return False
    if status != 404:
        raise ForgejoError(f"looking for exec's copy: Forgejo answered {status}")
    status, body = forgejo.api(
        "GET",
        "/v2/token",
        auth=("x-access-token", token),
        root=GIT_INSIDE_THE_CONTAINER,
    )
    if status != 200:
        raise ForgejoError(f"a registry token: Forgejo answered {status}")
    registry = f"{compose.address('forgejo')}:3000"
    config: dict[str, object] = {"auths": {registry: {"registrytoken": body["token"]}}}
    _crane(
        config, "copy", "--insecure", source, f"{registry}/{REPOSITORY}:{tag(source)}"
    )
    return True


def _crane(config: dict[str, object], *arguments: str) -> None:
    """crane, given `config` as a file in its container, never as an
    argument."""
    container = _docker(
        "create",
        "--network",
        "host",
        "--env",
        "DOCKER_CONFIG=/tmp/docker",
        CRANE,
        *arguments,
    ).strip()
    try:
        _docker("cp", "-", f"{container}:/tmp", stdin=_tar(json.dumps(config)))
        _docker("start", "--attach", container)
    finally:
        _docker("rm", "--force", container)


def _tar(config: str) -> bytes:
    data = config.encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        folder = tarfile.TarInfo("docker")
        folder.type = tarfile.DIRTYPE
        folder.mode = 0o700
        file = tarfile.TarInfo("docker/config.json")
        file.size = len(data)
        file.mode = 0o600
        for entry in (folder, file):
            entry.uid = entry.gid = CRANE_USER
        tar.addfile(folder)
        tar.addfile(file, io.BytesIO(data))
    return buffer.getvalue()


def _docker(*arguments: str, stdin: bytes | None = None) -> str:
    done = subprocess.run(["docker", *arguments], input=stdin, capture_output=True)
    if done.returncode != 0:
        raise ForgejoError(
            f"docker {arguments[0]} for exec's copy exited {done.returncode}\n"
            f"{done.stderr.decode('utf-8', 'replace').strip()}"
        )
    return done.stdout.decode("utf-8", "replace")
