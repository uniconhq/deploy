"""Making Change's checker: are the coins printed worth the amount, and as
few as can be?

Coins are 1, 7, 10 and 25. `answer` holds the fewest coins for every
amount from 0 to 1,000,000, two bytes each, little-endian. Score 1 for the
fewest, 0.5 for coins that add up but are more than needed, and a wrong
answer, scoring 0, otherwise. Each run says why, in its message.
"""

from pathlib import Path

import numpy

COINS = {1, 7, 10, 25}
OUTBOX = Path("/box/out")


def main() -> None:
    amount = int(Path("/data/input").read_text().split()[0])
    fewest = int(numpy.fromfile("/data/answer", dtype="<u2")[amount])
    try:
        coins = [int(word) for word in Path("/data/output/stdout").read_text().split()]
    except ValueError:
        coins = []
    if not coins or any(coin not in COINS for coin in coins):
        write("wrong_answer", "0", "Every coin must be 1, 7, 10 or 25.")
    elif sum(coins) != amount:
        write("wrong_answer", "0", f"The coins add up to {sum(coins)}, not {amount}.")
    elif len(coins) == fewest:
        write("accepted", "1", f"{fewest} coins, the fewest.")
    else:
        write("accepted", "0.5", f"{len(coins)} coins; {fewest} would do.")


def write(verdict: str, score: str, message: str) -> None:
    (OUTBOX / "verdict").write_text(f"{verdict}\n")
    (OUTBOX / "score").write_text(f"{score}\n")
    (OUTBOX / "message").write_text(f"{message}\n")


if __name__ == "__main__":
    main()
