"""judgekit/compare@v1: did the solution print the same words as `answer`?"""

from pathlib import Path

OUTBOX = Path("/box/out")

got = Path("/data/output/stdout").read_text(errors="replace").split()
want = Path("/data/answer").read_text(errors="replace").split()
right = got == want
(OUTBOX / "verdict").write_text("accepted\n" if right else "wrong_answer\n")
(OUTBOX / "score").write_text("1\n" if right else "0\n")
