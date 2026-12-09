"""The verdict script of judgekit/interactive@v1: whose run was it?

The linked entrant and judge steps run side by side and judge nothing;
each gives how it ended, and the values it wrote, as its `facts` file. A
judge that did not finish, or whose values do not hold, gives a
`values_error` there and the run ends with it, so this script only ever
reads a judge that finished with its verdict. exec runs it with the two
files as its data, at `/data/entrant` and `/data/judge`, and `program.yaml`
beside this file as its manifest. It writes its `verdict` and `score` in its outbox,
`/box/out`, by these rules, in order:

1. The judge's verdict stands when it is not `accepted`.
2. Otherwise a limit the entrant broke is the verdict, by its name, and its
   crash is `runtime_error`.
3. Otherwise the judge's `accepted`.

The score is 1 for `accepted` and 0 for any other verdict.
"""

import json
from pathlib import Path
from typing import Any

DATA = Path("/data")
OUTBOX = Path("/box/out")
ACCEPTED = "accepted"


def main() -> None:
    """Read both steps' facts, decide and write the values."""
    entrant = json.loads((DATA / "entrant").read_bytes())
    judge = json.loads((DATA / "judge").read_bytes())
    verdict = decide(entrant, judge)
    (OUTBOX / "verdict").write_text(f"{verdict}\n")
    (OUTBOX / "score").write_text("1\n" if verdict == ACCEPTED else "0\n")


def decide(entrant: dict[str, Any], judge: dict[str, Any]) -> str:
    """The verdict to write, by the rules above."""
    verdict = str(judge["values"]["verdict"])
    if verdict != ACCEPTED or entrant["ended"] == "finished":
        return verdict
    return word(entrant)


def word(program: dict[str, Any]) -> str:
    """The verdict for a program that did not finish: its limit, or
    `runtime_error` for a crash."""
    return "runtime_error" if program["ended"] == "crashed" else str(program["ended"])


if __name__ == "__main__":
    main()
