"""Closest Pair's checker, for judgekit/check@v1: are the two places
different, and how close is their sum to k? `answer` holds b, how far the
closest pair's sum is from k; a pair d away scores (b + 1) / (d + 1)."""

from fractions import Fraction
from pathlib import Path

OUTBOX = Path("/box/out")
lines = Path("/data/input").read_text().split("\n")
n, k = map(int, lines[0].split())
numbers = list(map(int, lines[1].split()))
best = int(Path("/data/answer").read_text())
words = Path("/data/output/stdout").read_text().split()


def write(verdict: str, score: Fraction) -> None:
    (OUTBOX / "verdict").write_text(f"{verdict}\n")
    (OUTBOX / "score").write_text(f"{float(score)}\n")


if len(words) != 2 or not all(word.isdigit() for word in words):
    write("wrong_answer", Fraction(0))
else:
    i, j = int(words[0]), int(words[1])
    if not (1 <= i <= n and 1 <= j <= n) or i == j:
        write("wrong_answer", Fraction(0))
    else:
        off = abs(numbers[i - 1] + numbers[j - 1] - k)
        write("accepted", Fraction(1) if off <= best else Fraction(best + 1, off + 1))
