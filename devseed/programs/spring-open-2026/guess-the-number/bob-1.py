to_judge = open("/pipes/to_judge", "w")
from_judge = open("/pipes/from_judge")
guess = 1
while True:
    print(guess, file=to_judge, flush=True)
    if from_judge.readline().strip() == "correct":
        break
    guess += 1
