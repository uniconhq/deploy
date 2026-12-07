"""Guess the Number's judge: answer up to 20 guesses at the secret in
`/data/input`, and write its verdict. Opening its pipes never waits, and
it finishes however the entrant behaves."""

from pathlib import Path
from typing import BinaryIO

secret = int(Path("/data/input").read_text())


def reply(replies: BinaryIO, word: str) -> bool:
    """Send `word`; False when the entrant has gone."""
    try:
        replies.write(f"{word}\n".encode())
    except BrokenPipeError:
        return False
    return True


def judge() -> str:
    with (
        open("/pipes/from_entrant") as guesses,
        open("/pipes/to_entrant", "wb", buffering=0) as replies,
    ):
        for _ in range(20):
            try:
                guess = int(guesses.readline())
            except ValueError:
                return "wrong_answer"  # the entrant left or sent no number
            if guess == secret:
                reply(replies, "correct")
                return "accepted"
            if not reply(replies, "higher" if guess < secret else "lower"):
                return "wrong_answer"
    return "wrong_answer"


Path("/box/out/verdict").write_text(f"{judge()}\n")
