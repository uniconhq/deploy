to_judge = open("/pipes/to_judge", "w")
from_judge = open("/pipes/from_judge")
low, high = 1, 1_000_000
while True:
    guess = (low + high) // 2
    print(guess, file=to_judge, flush=True)
    reply = from_judge.readline().strip()
    if reply == "correct":
        break
    if reply == "higher":
        low = guess + 1
    else:
        high = guess - 1
