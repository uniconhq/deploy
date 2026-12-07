"""The platform org and its package store, which bootstrap makes. These
run bootstrap's steps against the in-memory Forgejo of forgejo_fake.py.
"""

from __future__ import annotations

from bootstrap import main
from bootstrap.summary import Summary
from tests.forgejo_fake import FakeForgejo

TOKEN = "provisioning-token"


def _seed(forge: FakeForgejo) -> None:
    values = {"UNICON_FORGE_ADMIN_TOKEN": TOKEN}
    main._seed_platform(forge, values, Summary())


def test_the_platform_org_is_public_and_made_by_the_platform_account() -> None:
    forge = FakeForgejo()

    _seed(forge)

    assert forge.body_of("POST", "/orgs") == {
        "username": "unicon",
        "description": "Unicon's own repositories",
        "visibility": "public",
        "repo_admin_change_team_access": False,
    }
    assert forge.body_of("POST", "/orgs/unicon/repos") == {
        "name": "packages",
        "private": False,
        "default_branch": "main",
        "auto_init": False,
    }


def test_an_existing_private_package_store_is_made_public() -> None:
    """A job fetches the pieces from it with no credential."""
    forge = FakeForgejo()
    store = forge.seed("unicon/packages")
    store.private = True

    _seed(forge)

    assert store.private is False
    assert forge.body_of("PATCH", "/repos/unicon/packages") == {"private": False}
