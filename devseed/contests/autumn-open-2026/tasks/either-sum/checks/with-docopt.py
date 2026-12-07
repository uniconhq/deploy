# Docopt is the task's, built from its source.
from pathlib import Path

from docopt import docopt

docopt("Usage: sum", argv=[])
print(sum(int(word) for word in Path("/data/input").read_text().split()))
