from pathlib import Path

a, b = map(int, Path("/data/input").read_text().split())
print(a + b)
