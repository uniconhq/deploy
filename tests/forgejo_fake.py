"""A Forgejo that answers the API calls bootstrap makes for its orgs,
holding its organisations and repositories in memory: each repository's
visibility, Actions switch, default branch and head.

It stands in for Compose, the way bootstrap reaches Forgejo: its exec reads
the curl configuration bootstrap wrote to standard input and answers with a
body and a status the way curl's write-out prints them. Every request is kept,
so a test can say which calls a run made and with what; a push of
Forgejo.push_commit is kept in `pushes` and moves the repository's main.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from bootstrap.compose import Compose
from bootstrap.forgejo import API_INSIDE_THE_CONTAINER, GIT_INSIDE_THE_CONTAINER

ABSENT = (404, {"message": "not found"})


def read_config(stdin: str) -> dict[str, list[str]]:
    """The curl configuration bootstrap wrote, as name to values."""
    fields: dict[str, list[str]] = {}
    for line in stdin.splitlines():
        name, _, value = line.partition(" = ")
        fields.setdefault(name, []).append(json.loads(value) if value else "")
    return fields


@dataclass
class FakeRepo:
    private: bool = False
    has_actions: bool = True
    default_branch: str = "main"
    head: str | None = None


class FakeForgejo(Compose):
    def __init__(self) -> None:
        super().__init__(Path("."), [])
        self.orgs: set[str] = set()
        self.visibility: dict[str, str] = {}
        self.repos: dict[str, FakeRepo] = {}
        self.requests: list[tuple[str, str]] = []
        self.bodies: list[tuple[str, str, Any]] = []
        self.pushes: list[tuple[tuple[str, ...], str | None]] = []

    def seed(self, full_name: str) -> FakeRepo:
        """A repository already there."""
        self.orgs.add(full_name.split("/")[0])
        repo = FakeRepo()
        self.repos[full_name] = repo
        return repo

    def writes(self) -> list[tuple[str, str]]:
        return [request for request in self.requests if request[0] != "GET"]

    def body_of(self, method: str, path: str) -> Any:
        """The body of the last request with this method and path."""
        for seen_method, seen_path, body in reversed(self.bodies):
            if (seen_method, seen_path) == (method, path):
                return body
        raise AssertionError(f"no {method} {path} was made")

    def execute(
        self,
        service: str,
        *arguments: str,
        user: str | None = None,
        stdin: str | None = None,
    ) -> str:
        if arguments[0] == "sh":
            # push_commit: the commit lands on the repository's main.
            self.pushes.append((arguments, stdin))
            commit, target = arguments[-2:]
            repo = self.repos[target.removeprefix(f"{GIT_INSIDE_THE_CONTAINER}/")[:-4]]
            repo.head = commit
            return ""
        assert arguments == ("curl", "--config", "-")
        assert stdin is not None
        config = read_config(stdin)
        method = config["request"][0]
        url = urlsplit(config["url"][0].removeprefix(API_INSIDE_THE_CONTAINER))
        body = json.loads(config["data"][0]) if "data" in config else None
        self.requests.append((method, url.path))
        self.bodies.append((method, url.path, body))
        status, answer = self._answer(method, url.path.split("/")[1:], body)
        return f"{json.dumps(answer) if answer is not None else ''}\n{status}"

    def _answer(self, method: str, parts: list[str], body: Any) -> tuple[int, Any]:
        if parts[0] == "orgs":
            return self._orgs(method, parts[1:], body)
        if parts[0] == "repos" and len(parts) >= 3:
            full_name = f"{parts[1]}/{parts[2]}"
            if full_name not in self.repos:
                return ABSENT
            return self._repo(method, self.repos[full_name], parts[3:], body)
        raise AssertionError(f"unexpected {method} /{'/'.join(parts)}")

    def _orgs(self, method: str, rest: list[str], body: Any) -> tuple[int, Any]:
        if method == "POST" and not rest:
            self.orgs.add(body["username"])
            self.visibility[body["username"]] = body["visibility"]
            return 201, {"username": body["username"]}
        if method == "GET" and len(rest) == 1:
            return (200, {"username": rest[0]}) if rest[0] in self.orgs else ABSENT
        if method == "POST" and len(rest) == 2 and rest[1] == "repos":
            full_name = f"{rest[0]}/{body['name']}"
            assert full_name not in self.repos, f"{full_name} made twice"
            self.repos[full_name] = FakeRepo(
                private=body["private"], default_branch=body["default_branch"]
            )
            return 201, {"name": body["name"]}
        raise AssertionError(f"unexpected {method} /orgs/{'/'.join(rest)}")

    def _repo(
        self, method: str, repo: FakeRepo, rest: list[str], body: Any
    ) -> tuple[int, Any]:
        route = (method, rest[0] if rest else "")
        if route == ("GET", ""):
            return 200, {"private": repo.private, "has_actions": repo.has_actions}
        if route == ("PATCH", ""):
            if "private" in body:
                repo.private = body["private"]
            if "has_actions" in body:
                repo.has_actions = body["has_actions"]
            return 200, {"private": repo.private}
        if route == ("GET", "branches"):
            if repo.head is None or rest[1] != repo.default_branch:
                return ABSENT
            return 200, {"name": rest[1], "commit": {"id": repo.head}}
        raise AssertionError(f"unexpected {method} {'/'.join(rest)}")
