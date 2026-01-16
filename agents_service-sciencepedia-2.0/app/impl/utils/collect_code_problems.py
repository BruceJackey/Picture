import json
import shutil
import sys
from pathlib import Path

subject_dir = Path(sys.argv[1])
raw_dir = subject_dir / "raw"
out_dir = Path(sys.argv[2])
count = 0
for field_dir in [f for f in raw_dir.iterdir() if f.is_dir()]:
    for problem_dir in [f for f in field_dir.iterdir() if f.is_dir()]:
        with open(problem_dir / "log.json", "r") as f:
            log = json.load(f)
        if log["answer_type"] == "code":
            if "assessor" not in log or log["assessor"]["score"] == 0:
                continue
            if (problem_dir / "generator_output.json").is_file():
                new_problem_dir = out_dir / problem_dir.relative_to(subject_dir)
                if new_problem_dir.is_dir():
                    continue
                new_problem_dir.mkdir(parents=True, exist_ok=True)
                # shutil.copy(problem_dir / "generator_output.json", new_problem_dir / "generator_output.json")
                with open(problem_dir / "generator_output.json", "r") as f:
                    problem = json.load(f)
                with open(new_problem_dir / "generator_output.json", "w") as f:
                    json.dump({"task_id": problem["task_id"], "problem": problem["problem"]}, f, indent=4)
                log.pop("generator_agent", None)
                log.pop("solver_agent", None)
                log.pop("verify_status", None)
                with open(new_problem_dir / "log.json", "w") as f:
                    json.dump(log, f, indent=4)
                count += 1
print(count)
