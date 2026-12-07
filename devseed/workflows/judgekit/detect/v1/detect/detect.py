"""judgekit/detect@v1: is the solution C++ or Python?"""

from pathlib import Path

code = Path("/data/code").read_text(errors="replace")
language = "cpp" if "#include" in code else "python"
Path("/box/out/language").write_text(f"{language}\n")
