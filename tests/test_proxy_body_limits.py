"""Each question the proxy asks the backend before it lets a request
through (`auth_request`) takes a body as large as the location asking it,
since nginx checks the request's Content-Length against the question's own
location too. Read from the config as nginx reads it: each location's own
`client_max_body_size`, else its server's, else nginx's own 1 MiB, with
each `include` it names read in.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pytest

PROXY = Path(__file__).resolve().parent.parent / "proxy"
CONFIG = (PROXY / "nginx.conf").read_text()
INCLUDED = "/etc/nginx/"
NGINX_DEFAULT = 1 << 20
UNITS = {"": 1, "k": 1 << 10, "m": 1 << 20, "g": 1 << 30}
TOKEN = re.compile(r'#[^\n]*|"(?:[^"\\]|\\.)*"|[{};]|[^\s{};"#]+')


@dataclass
class Block:
    """One block of the config: its header's words, its own directives, each
    as its words, and the blocks inside it."""

    header: list[str]
    directives: list[list[str]] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)

    def directive(self, name: str) -> list[str] | None:
        found = [words for words in self.directives if words[0] == name]
        return found[-1] if found else None


def _parsed(text: str) -> Block:
    root = Block([])
    stack = [root]
    words: list[str] = []
    for token in TOKEN.findall(text):
        if token.startswith("#"):
            continue
        if token == "{":
            block = Block([word.strip('"') for word in words])
            stack[-1].blocks.append(block)
            stack.append(block)
            words = []
        elif token == "}":
            stack.pop()
        elif token == ";":
            if words[0] == "include" and words[1].startswith(INCLUDED):
                shared = _parsed((PROXY / words[1].removeprefix(INCLUDED)).read_text())
                stack[-1].directives.extend(shared.directives)
            else:
                stack[-1].directives.append(words)
            words = []
        else:
            words.append(token.strip('"'))
    assert stack == [root]
    return root


def _bytes(size: str) -> int:
    found = re.fullmatch(r"(\d+)([kmg]?)", size.lower())
    assert found is not None, size
    return int(found.group(1)) * UNITS[found.group(2)]


def _limit(location: Block, server: Block) -> int:
    for block in (location, server):
        found = block.directive("client_max_body_size")
        if found is not None:
            return _bytes(found[1])
    return NGINX_DEFAULT


def _asked() -> list[tuple[str, int, int]]:
    """Each location that asks a question, its limit, and the limit of the
    location the question goes to, in the same server."""
    found = []
    for server in _parsed(CONFIG).blocks:
        if server.header != ["server"]:
            continue
        locations = [block for block in server.blocks if block.header[0] == "location"]
        exact = {
            block.header[2]: block for block in locations if block.header[1:2] == ["="]
        }
        for location in locations:
            asks = location.directive("auth_request")
            if asks is None or asks[1] == "off":
                continue
            assert asks[1] in exact, f"{asks[1]} has no location of its own"
            door = exact[asks[1]]
            found.append(
                (
                    " ".join(location.header[1:]),
                    _limit(location, server),
                    _limit(door, server),
                )
            )
    return found


def test_every_question_is_asked_from_somewhere() -> None:
    asked = [name for name, _, _ in _asked()]
    assert any("/-/uploads/" in name for name in asked), asked
    assert sum("/-/downloads/" in name for name in asked) == 7, asked


@pytest.mark.parametrize(("location", "own", "door"), _asked())
def test_a_question_takes_a_body_as_large_as_the_location_asking_it(
    location: str, own: int, door: int
) -> None:
    assert door >= own, location


def test_the_upload_door_takes_what_forgejo_stores() -> None:
    uploads = [(own, door) for name, own, door in _asked() if "/-/uploads/" in name]
    assert uploads == [(2 << 30, 2 << 30)]
