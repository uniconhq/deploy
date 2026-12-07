"""The image manifest: which one a run reads, the shape it has to have, and
what bootstrap takes from it for .env.

Every image is a reference by digest, because a tag can be moved under a
running stack and a digest cannot; a manifest that names a tag is refused
before anything starts.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from bootstrap import images, main
from bootstrap.images import ManifestError

DEPLOY = Path(__file__).resolve().parent.parent
EXEC = "ghcr.io/uniconhq/primitive-exec@sha256:" + "a" * 64


def _write(path: Path, document: Any) -> Path:
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_the_release_manifest_loads_with_no_exec_yet() -> None:
    """No exec with what a job's steps need is released, so the release
    manifest loads, and only writing labels from it is refused."""
    manifest = images.load(DEPLOY / images.RELEASE_MANIFEST)

    with pytest.raises(ManifestError, match="has no exec"):
        _ = manifest.exec


@pytest.mark.parametrize(
    "reference",
    [
        "ghcr.io/uniconhq/primitive-exec:v4.0.0",
        "ghcr.io/uniconhq/primitive-exec@sha256:abc",
        "primitive-exec@sha256:" + "a" * 64,
        "",
        None,
    ],
)
def test_an_image_not_named_by_digest_is_refused(
    tmp_path: Path, reference: Any
) -> None:
    path = _write(tmp_path / "images.json", {"images": {"exec": reference}})

    with pytest.raises(ManifestError, match=r"images\.exec is not an image"):
        images.load(path)


def test_a_manifest_names_its_exec(tmp_path: Path) -> None:
    path = _write(tmp_path / "images.json", {"images": {"exec": EXEC}})

    assert images.load(path).exec == EXEC


def test_a_manifest_names_exec_with_its_release_tag_beside_the_digest(
    tmp_path: Path,
) -> None:
    tagged = EXEC.replace("@", ":v5.0.0@")
    path = _write(tmp_path / "images.json", {"images": {"exec": tagged}})

    assert images.load(path).exec == tagged


def test_a_manifest_without_images_is_refused(tmp_path: Path) -> None:
    path = _write(tmp_path / "images.json", {"exec": EXEC})

    with pytest.raises(ManifestError, match="`images` is not an object"):
        images.load(path)


def test_a_missing_manifest_is_named(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="missing"):
        images.load(tmp_path / "images.json")


def test_the_local_manifest_is_read_when_a_build_wrote_one(tmp_path: Path) -> None:
    assert images.choose(tmp_path, None) == tmp_path / "images.json"
    (tmp_path / "images.local.json").write_text("{}")
    assert images.choose(tmp_path, None) == tmp_path / "images.local.json"
    assert images.choose(tmp_path, Path("other.json")) == tmp_path / "other.json"


def test_a_manifest_named_off_a_development_stack_is_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        main.main(["-f", "compose.yaml", "--images", "images.json"])

    assert "only a development stack" in capsys.readouterr().err
