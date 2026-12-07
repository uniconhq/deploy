"""The orgs bootstrap makes and the repositories it keeps in them: the
platform org `unicon` with its package store, and the action copies
(actions.py).

Every org is public, and the platform org's only owner is the platform
account, because bootstrap makes it with that account's token. Every call
goes through the Forgejo API from inside its container, with the admin
token, the way forgejo.py reaches it. Anything the API answers 404 for is
absent; any other refusal stops the run.
"""

from __future__ import annotations

from typing import Any

from bootstrap.forgejo import Forgejo, ForgejoError

PLATFORM_ORG = "unicon"
PLATFORM_ORG_DESCRIPTION = "Unicon's own repositories"
DEFAULT_BRANCH = "main"


class PlatformRepos:
    def __init__(self, forgejo: Forgejo, token: str) -> None:
        self._forgejo = forgejo
        self._token = token

    def ensure_platform_org(self) -> bool:
        """Returns True if this run created the platform org.

        Made with the admin token, so its Owners team holds the
        platform account and nobody else.
        """
        return self.ensure_org(PLATFORM_ORG, PLATFORM_ORG_DESCRIPTION)

    def ensure_org(self, org: str, description: str) -> bool:
        """Returns True if this run created the org."""
        if self._found("GET", f"/orgs/{org}") is not None:
            return False
        _ok(
            self._call(
                "POST",
                "/orgs",
                body={
                    "username": org,
                    "description": description,
                    "visibility": "public",
                    "repo_admin_change_team_access": False,
                },
            )
        )
        return True

    def ensure_repository(self, org: str, repo: str) -> bool:
        """Create the repository public, or make it public.

        Writes use the default branch, with no first commit of Forgejo's own.
        """
        found = self._found("GET", f"/repos/{org}/{repo}")
        if found is not None:
            if found.get("private"):
                body = {"private": False}
                _ok(self._call("PATCH", f"/repos/{org}/{repo}", body=body))
                return True
            return False
        _ok(
            self._call(
                "POST",
                f"/orgs/{org}/repos",
                body={
                    "name": repo,
                    "private": False,
                    "default_branch": DEFAULT_BRANCH,
                    "auto_init": False,
                },
            )
        )
        return True

    def ensure_actions_off(self, org: str, repo: str) -> bool:
        """Returns True if this run turned Actions off on the repository."""
        found = _ok(self._call("GET", f"/repos/{org}/{repo}"))
        if not found.get("has_actions"):
            return False
        _ok(self._call("PATCH", f"/repos/{org}/{repo}", body={"has_actions": False}))
        return True

    def head(self, org: str, repo: str) -> str | None:
        """The commit at the tip of the default branch, or None for a
        repository with no commit yet.
        """
        branch = self._found("GET", f"/repos/{org}/{repo}/branches/{DEFAULT_BRANCH}")
        return None if branch is None else str(branch["commit"]["id"])

    def _found(self, method: str, path: str) -> Any | None:
        """The body of an answer, or None when Forgejo has no such thing."""
        status, body = self._call(method, path)
        if status == 404:
            return None
        return _ok((status, body))

    def _call(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        return self._forgejo.api(method, path, token=self._token, body=body)


def _ok(answer: tuple[int, Any]) -> Any:
    status, body = answer
    if status >= 400:
        raise ForgejoError(f"Forgejo answered {status}: {str(body)[:200]}")
    return body
