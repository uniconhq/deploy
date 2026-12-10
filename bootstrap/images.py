"""The image manifest: the one image every grading job runs in, by digest.

`images.json` in this repo is the release manifest. It pins exec, the
image every job of a grading run runs in, which holds exec and what the
job's own steps need. Bootstrap writes it to `.env` as UNICON_EXEC_IMAGE,
which every job names through its run input, and a grading machine gets
it written into the setup script the platform serves (machine/setup.py).

    {"images": {"exec": "ghcr.io/uniconhq/primitive-exec:v5.0.0@sha256:<64 hex>"}}

The release manifest names exec with its release tag beside the digest.
The tag says which release that is, so forge's tests can check that the
`primitive.yaml` forge ships a copy of is that release's; the digest is
what runs.

A development machine builds it from the primitive-exec checkout instead,
pushes it to a registry on localhost to learn its digest, and writes
`images.local.json` in the same shape, with no tag
(scripts/build-images.py). Bootstrap reads the local manifest when it is
there and the release manifest otherwise, unless told which with --images.

The image is a reference by digest, because what a stack grades with must
not change under it: a tag can be moved, a digest cannot. A manifest that
names a tag with no digest is refused before anything starts.

Bootstrap refuses a manifest with no exec, so a stack is set up only
once an exec is named. No exec with what a job's steps need is released
yet, so the release manifest names none and only a local build sets a
stack up.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

RELEASE_MANIFEST = "images.json"
LOCAL_MANIFEST = "images.local.json"

EXEC = "exec"

_BY_DIGEST = re.compile(
    r"^[a-z0-9]+(?:[.-][a-z0-9]+)*(?::[0-9]+)?"
    r"(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)+"
    r"(?::[A-Za-z0-9_][A-Za-z0-9_.-]{0,127})?"
    r"@sha256:[0-9a-f]{64}$"
)


class ManifestError(ValueError):
    """The image manifest is missing or does not have the shape above."""


@dataclass(frozen=True)
class Manifest:
    path: Path
    images: dict[str, str]

    @property
    def exec(self) -> str:
        """The image every job of a grading run runs in."""
        if EXEC not in self.images:
            raise ManifestError(f"{self.path}: `images` has no {EXEC}")
        return self.images[EXEC]


def is_by_digest(reference: str) -> bool:
    return bool(_BY_DIGEST.match(reference))


def choose(directory: Path, given: Path | None) -> Path:
    """The manifest this run reads: the one asked for, else the local one
    when a build has written it, else the release manifest.
    """
    if given is not None:
        return given if given.is_absolute() else directory / given
    local = directory / LOCAL_MANIFEST
    return local if local.exists() else directory / RELEASE_MANIFEST


def load(path: Path) -> Manifest:
    """Read and check a manifest."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ManifestError(f"{path} is missing") from None
    except json.JSONDecodeError as failure:
        raise ManifestError(f"{path} is not JSON: {failure}") from None
    if not isinstance(document, dict):
        raise ManifestError(f"{path}: the top level is not an object")
    return Manifest(path=path, images=_images(path, document.get("images")))


def _images(path: Path, value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ManifestError(f"{path}: `images` is not an object")
    images: dict[str, str] = {}
    for name, reference in value.items():
        images[str(name)] = _digest(path, f"images.{name}", reference)
    return images


def _digest(path: Path, where: str, reference: Any) -> str:
    if not isinstance(reference, str) or not is_by_digest(reference):
        raise ManifestError(
            f"{path}: {where} is not an image reference by digest "
            "(name[:tag]@sha256:<64 hex>)"
        )
    return reference
