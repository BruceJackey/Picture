import json
import shutil
import sys
from pathlib import Path

subject_dir = Path(sys.argv[1])
raw_dir = subject_dir / "raw"
count = 0
for field_dir in [f for f in raw_dir.iterdir() if f.is_dir()]:
    for problem_dir in [f for f in field_dir.iterdir() if f.is_dir()]:
        with open(problem_dir / "log.json", "r") as f:
            log = json.load(f)
        if log["answer_type"] == "code":
            count += 1
        else:
            shutil.rmtree(problem_dir)
print(count)
