import argparse
import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv
from google.adk.sessions.database_session_service import DatabaseSessionService
load_dotenv()


async def main():
    parser = argparse.ArgumentParser(description="Collect succeeded problems")
    parser.add_argument("input_dir", help="Input subject dir")
    parser.add_argument("output_dir", help="Output subject dir")
    parser.add_argument("-s", "--session", nargs="*", default=[], help="Store sessions for which model")
    args = parser.parse_args()
    subject_dir = Path(args.input_dir)
    raw_dir = subject_dir / "raw"
    out_dir = Path(args.output_dir)
    if args.session:
        service = DatabaseSessionService(os.getenv("AGENT_SESSION_DB_URL"))

    count = 0
    score1 = 0
    score2 = 0
    score3 = 0
    for field_dir in [f for f in raw_dir.iterdir() if f.is_dir()]:
        for problem_dir in [f for f in field_dir.iterdir() if f.is_dir()]:
            with open(problem_dir / "log.json", "r") as f:
                try:
                    log = json.load(f)
                except Exception:
                    continue
                if "verify_status" in log:
                    status = log["verify_status"][0]
                    if all(status["model_answer_flag"].values()):
                        if "assessor" in log:
                            if log["assessor"]["score"] == 0:
                                continue
                            elif log["assessor"]["score"] == 1:
                                score1 += 1
                            elif log["assessor"]["score"] == 2:
                                score2 += 1
                            elif log["assessor"]["score"] == 3:
                                score3 += 1
                        new_problem_dir = out_dir / problem_dir.relative_to(subject_dir)
                        if new_problem_dir.is_dir():
                            continue
                        new_problem_dir.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copytree(problem_dir, new_problem_dir)
                        count += 1
                        for solver in log["solver_agent"]:
                            if solver["model"] in args.session:
                                session_id = solver["session_id"]
                                session = await service.get_session(
                                    app_name="problem_curator",
                                    user_id="solver",
                                    session_id=session_id,
                                )
                                with open(new_problem_dir / f"{session_id}.json", "w") as f:
                                    f.write(session.model_dump_json(indent=4))

    print(count, score3, score2, score1)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "stat.json", "w") as f:
        json.dump({
            "total": count,
            "score3": score3,
            "score2": score2,
            "score1": score1,
        }, f, indent=4)


asyncio.run(main())

