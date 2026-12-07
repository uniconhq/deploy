with open("/data/input") as data:
    n, k = map(int, data.readline().split())
    numbers = list(map(int, data.readline().split()))
place = {x: i for i, x in enumerate(numbers)}
for i, x in enumerate(numbers):
    need = k - x
    if need != x and need in place:
        print(i + 1, place[need] + 1)
        break
