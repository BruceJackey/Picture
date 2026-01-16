import re
import sys
import json
import argparse
import contextlib
import io
from pathlib import Path
from datetime import datetime
from TP_reward import compute_score, last_boxed_only_string, remove_boxed

# Initialize latest_batch_time. This will be updated by the collection functions.
latest_batch_time = datetime.fromisoformat("1900-06-15T00:00:00")


def get_model_list():
    # adapted from llm_config.py
    MODEL_MAPPING = {
        # cst
        ("cst", "deepseek-r1:671b-64k"): "deepseek/deepseek-r1:671b-64k",
        # dp-tech
        ("custom", "o4-mini"): "custom/o4-mini",
        ("custom", "gemini-2.5-pro-preview"): "custom/o4-mini",  # do not change this, this is on purpose, not a typo
        # openai
        ("openai", "gpt-4o"): "openai/gpt-4o",
        ("openai", "gpt-4o-mini"): "openai/gpt-4o-mini",
        ("openai", "o3"): "openai/o3",
        ("openai", "o3-mini"): "openai/o3-mini",
        ("openai", "DeepSeek-R1-671B"): "openai/DeepSeek-R1-671B",
        # volcengine
        ("volcengine", "deepseek-r1-250528"): "volcengine/deepseek-r1-250528",
        ("volcengine", "doubao-seed-1-6-250615"): "volcengine/doubao-seed-1-6-250615",
        ("volcengine", "doubao-seed-1-6-thinking-250615"): "volcengine/doubao-seed-1-6-thinking-250615",
        # openrouter
        ("openrouter", "deepseek-r1-0528"): "openrouter/deepseek/deepseek-r1-0528",
        ("openrouter", "gemini-2.5-pro-preview"): "openrouter/google/gemini-2.5-pro-preview",
    }
    models = []
    for model in MODEL_MAPPING.values():
        models.append(normalize_model(model))
    return sorted(set(models))


def normalize_model(model):
    model = model.rsplit("/", 1)[-1]
    # deepseek
    if model.startswith("deepseek-r1") or model.startswith("DeepSeek-R1"):
        model = "deepseek-r1"
    elif model.startswith("deepseek-v3"):
        model = "deepseek-v3"
    # doubao
    elif model.startswith("doubao-seed-1-6"):
        model = "doubao-seed-1-6"
    elif model.startswith("doubao-seed-1-6-thinking"):
        model = "doubao-seed-1-6-thinking"
    # gemini
    elif model.startswith("gemini-2.5-pro-preview"):
        model = "gemini-2.5-pro-preview"
    # openai
    elif model.startswith("gpt-4o-mini"):
        model = "gpt-4o-mini"
    elif model.startswith("gpt-4o"):
        model = "gpt-4o"
    elif model.startswith("o3-mini"):
        model = "o3-mini"
    elif model.startswith("o3"):
        model = "o3"
    elif model.startswith("o4-mini"):
        model = "o4-mini"
    # pre-log.json stage run without model information
    elif model is None:
        return None
    # upcaptured model,
    else:
        sys.exit(f"Uncaptured model: {model}")
    return model


def get_solver_files(problem_dir):
    pattern_numbered = re.compile(r"^solver_output-(\d+)\.json$")
    files = []

    for f in Path(problem_dir).iterdir():
        if not f.is_file():
            continue
        if f.name == "solver_output.json":
            files.append((0, f))
        else:
            match = pattern_numbered.fullmatch(f.name)
            if match:
                files.append((int(match.group(1)), f))

    # Sort by the numeric key: 0 for unnumbered, then increasing numbers
    return [f for _, f in sorted(files)]


def collect_field_problems(field_directory, batch_time: datetime, write_file: bool = False):
    """
    Compare answer fields and collect verified problems for a single field.

    Args:
        field_directory (Path or str): Base directory for the field.
        batch_time (datetime): Time for the last batch data submission.
        write_file (bool): Whether to write a verified problem file in the field directory.

    Returns:
        tuple[dict, dict]: A tuple containing the problem package and statistics info.
    """
    # Use global keyword to modify the global variable
    global latest_batch_time

    info = {}
    field_dir = Path(field_directory)
    metadata_file = field_dir / "metadata.json"
    try:
        with open(metadata_file, "r", encoding='utf-8') as f:
            metadata = json.load(f)
        field = metadata.get("field")
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"{field_dir.name} skipped due to Error reading metadata.json: {e}")
        return {}, {}

    question_list_file = field_dir / "question_list.json"
    try:
        with open(question_list_file, "r", encoding='utf-8') as f:
            question_num = len(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"{field_dir.name} skipped due to Error reading question_list.json: {e}")
        return {}, {}

    problems = []
    stats = {"generator_num": 0, "solver_num": 0, "all_solver_num": 0, "compared_num": 0, "verified_num": 0}

    for problem_dir in field_dir.iterdir():
        if not (problem_dir.is_dir() and problem_dir.name.isdigit()):
            continue

        n = int(problem_dir.name)
        log_file = problem_dir / "log.json"
        generator_file = problem_dir / "generator_output.json"
        solver_file_list = get_solver_files(problem_dir)

        try:
            if not log_file.exists():
                info[n] = {"status": "log_file_missing"}
                continue
            with open(log_file, 'r', encoding='utf-8') as f:
                log_data = json.load(f)

            if not generator_file.exists() or solver_file_list == []:
                log_data["verify_status"]  = None
                log_data["agreed_answers"] = None
                log_data["model_answers"]  = None
                log_data["verified_at"]    = datetime.now().isoformat()
                with open(log_file, 'w', encoding='utf-8') as f:
                    json.dump(log_data, f, indent=4)
                continue

            if not generator_file.exists():
                info[n] = {"status": "generator_file_missing"}
                continue
            if solver_file_list == []:
                info[n] = {"status": "solver_file_missing"}
                continue

            stats["generator_num"] += 1
            stats["solver_num"] += 1
            stats["all_solver_num"] += len(solver_file_list)

            solver_times = []
            
            if isinstance(log_data["solver_agent"], dict):
                if len(solver_file_list) != 1:
                    sys.exit("Error 1: solver files number != solver agents number in {log_file}")
                solver_timestamp_str = log_data.get("solver_agent", {}).get("timestamp")
                if not solver_timestamp_str:
                    info[n] = {"status": "solver_timestamp_missing"}
                    continue
                try:
                    solver_timestamp = datetime.fromisoformat(solver_timestamp_str)
                except:
                    sys.exit("Error: Invalid solver timestamp format in {log_file}")
                solver_times.append(solver_timestamp)

            elif isinstance(log_data["solver_agent"], list):
                solver_agents = log_data.get("solver_agent", [])
                if len(solver_agents) != len(solver_file_list):
                    sys.exit("Error n: solver files number != solver agents number in {log_file}")
                for solver_agent in solver_agents:
                    solver_timestamp_str = solver_agent.get("timestamp")
                    if not solver_timestamp_str:
                        info[n] = {"status": "solver_timestamp_missing in {log_file}"}
                        continue
                    try:
                        solver_timestamp = datetime.fromisoformat(solver_timestamp_str)
                    except:
                        sys.exit("Error: Invalid solver timestamp format in {log_file}")
                    solver_times.append(solver_timestamp)

            # get the lastest time stamp from solver agent
            solver_timestamp = max(solver_times)
            if solver_timestamp < batch_time:
                continue
            # Update the latest timestamp found in this batch
            if solver_timestamp > latest_batch_time:
                latest_batch_time = solver_timestamp

            with open(generator_file, 'r', encoding='utf-8') as f:
                generator_data = json.load(f)
            generator_answer = generator_data.get("answer", "")
            if not generator_answer:
                info[n] = {"status": "generator_answer_missing_or_empty"}
                continue

            # compare Whether ALL solver answer agrees with the generator answer
            answers_match = True
            for solver_file in solver_file_list:
                with open(solver_file, 'r', encoding='utf-8') as f:
                    solver_data = json.load(f)
                solver_answer = remove_boxed(last_boxed_only_string(solver_data.get("answer", "")))
                if not solver_answer:
                    info[n] = {"status": "solver_answer_missing_or_empty"}
                    sys.exit("Error: solver answer missing or empty in {solver_file}")
                with contextlib.redirect_stdout(io.StringIO()):
                    reward = compute_score("theoretical_physics", generator_answer, solver_answer)
                    match = reward["acc"]
                if not match:
                    answers_match = False
                    break
            stats["compared_num"] += 1
            info[n] = {"status": "compared", "answers_match": answers_match}

            # update "verify_status" and "agreed_answers"
            verify_status = "success" if answers_match else "fail"
            log_data["verify_status"] = verify_status
            generator_answer = remove_boxed(last_boxed_only_string(generator_answer))
            if answers_match:
                log_data["agreed_answers"] = generator_answer
            else:
                log_data["agreed_answers"] = None

            # update model_answers and verified_at part
            if isinstance(log_data["generator_agent"], dict):
                generator_model = log_data["generator_agent"].get("model")
                generator_model = normalize_model(generator_model)
            else:
                sys.exit(f"Error: Invalid generator_agent field in {log_file}")

    
            model_answers = {generator_model: generator_answer}
            if isinstance(log_data["solver_agent"], dict):
                solver_model = log_data["solver_agent"].get("model")
                solver_model = normalize_model(solver_model)
                json_file = problem_dir/ "solver_output.json"
                with open(json_file, 'r', encoding='utf-8') as f:
                    solver_data = json.load(f)
                solver_solutions = solver_data.get("solution")
                solver_answer = solver_data.get("answer")
                solver_answer = remove_boxed(last_boxed_only_string(solver_answer))
                model_answers = model_answers | {solver_model: solver_answer}
            elif isinstance(log_data["solver_agent"], list):
                solver_solutions = []
                for solver_agent in log_data["solver_agent"]:
                    solver_model  = solver_agent.get("model")
                    solver_model = normalize_model(solver_model)
                    json_file = problem_dir/ solver_agent.get("output_file", "solver_output.json")
                    with open(json_file, 'r', encoding='utf-8') as f:
                        solver_data = json.load(f)
                    solver_solutions.append(solver_data.get("solution"))
                    solver_answer = solver_data.get("answer")
                    solver_answer = remove_boxed(last_boxed_only_string(solver_answer))
                    model_answers = model_answers | {solver_model: solver_answer}
            else:
                sys.exit(f"Error: Invalid solver_agent field in {log_file}") 

            log_data["model_answers"] = model_answers
            log_data["verified_at"] = datetime.now().isoformat()

            with open(log_file, 'w', encoding='utf-8') as f:
                json.dump(log_data, f, indent=4, ensure_ascii=False)

            # add the problem with verified answers to the problem package
            if answers_match:
                stats["verified_num"] += 1
                single_problem = {
                    "question": generator_data.get("problem"),
                    "generator_solution": generator_data.get("solution"),
                    "solver_solution": solver_solutions,
                    "answer": generator_answer
                }

                extra_info = {
                    "extra_info": {
                        "type": "theoretical_physics",
                        "system_prompt": ""
                    }
                }

                single_problem = single_problem | log_data
                single_problem = single_problem | extra_info
                problems.append(single_problem)

        except (json.JSONDecodeError, ValueError) as e:
            info[n] = {"status": "parse_error", "error": str(e)}
        except Exception as e:
            info[n] = {"status": "unknown_error", "error": str(e)}

    problem_package = {
        "problems": problems,
        "extra_info": {
            "name": "theoretical_physics",
            "description": field,
            "version": "1.0",
            "created_at": datetime.now().isoformat(),
            "source": "",
            "total_problems": len(problems)
        }
    }

    full_info = {"question_num": question_num, **stats, "details": info}

    if write_file and problems:
        output_file = field_dir / f"problems-{len(problems)}.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(problem_package, f, indent=4, ensure_ascii=False)

    return problem_package, full_info


def get_problem_statistics(raw_dir: str, batch_time: datetime):
    """get generated problem statistics in the raw directory containing field directories."""
    raw_path = Path(raw_dir)
    verified_path = raw_path.parent / "verified"
    verified_path.mkdir(exist_ok=True)

    if batch_time is None:
        batch_time = datetime.fromisoformat("1900-06-15T00:00:00")

    stat = {}
    n = 0
    # total numbers
    generator_num, solver_num, verified_num = 0, 0, 0
    for field_dir in raw_path.iterdir():
        if field_dir.is_dir():
            _, info = collect_field_problems(field_dir, batch_time)
            dic = {}
            dic["field"] = field_dir.name
            dic["generator_num"] = info["generator_num"]
            dic["solver_num"] = info["solver_num"]
            dic["verified_num"] = info["verified_num"]
            n += 1
            stat[n] = dic
            generator_num += info["generator_num"]
            solver_num += info["solver_num"]
            verified_num += info["verified_num"]
    stat["batch_time"] = batch_time.isoformat()

    print("-----------------------------------------------------------------------")
    print(" verified_num,  verified_pct,  generator_num/solver_num,  field")
    print("-----------------------------------------------------------------------")
    dict_stats = [s for s in stat.values() if isinstance(s, dict)]
    dict_stats.sort(key=lambda s: s['verified_num'])
    for s in dict_stats:
        pct = s['verified_num']/s['solver_num'] if s['solver_num'] else 0
        print(f"{s['verified_num']:>5d}, {pct:4.0%}, {s['generator_num']:>4d}/{s['solver_num']:<3d},  {s['field']}")

    print("-----------------------------------------------------------------------")
    print(" total verified_num, verified_pct, generator_num/solver_num")
    print("-----------------------------------------------------------------------")
    pct = verified_num/solver_num if solver_num else 0
    print(f"{verified_num:>6d}, {pct:4.0%}, {generator_num:>6d}/{solver_num:<6d}")

    stat_file = verified_path / "stat.json"
    with open(stat_file, "w", encoding="utf-8") as f:
        json.dump(stat, f, indent=4, ensure_ascii=False)


def collect_all_problems(raw_dir: str, batch_time: datetime):
    """Collect all problems in the raw directory containing field directories."""
    raw_path = Path(raw_dir)
    verified_path = raw_path.parent / "verified"
    verified_path.mkdir(exist_ok=True)
    batch_time_file = verified_path / "last_batch_time.txt"

    if batch_time is None:
        if batch_time_file.exists():
            # automatical mode: subsequent run for incremental problem update after the first time run
            try:
                with open(batch_time_file, "r", encoding="utf-8") as f:
                    batch_time = datetime.fromisoformat(f.read().strip())
            except:
                sys.exit(f"Error: Invalid ISO format in {batch_time_file.name}")
        else:
            # automatical mode: first time run
            batch_time = datetime.fromisoformat("1900-06-15T00:00:00")

    collected_problems = {"problems": []}
    total_compared = 0

    print("---------------------------------------------------")
    for field_dir in raw_path.iterdir():
        if field_dir.is_dir():
            data, info = collect_field_problems(field_dir, batch_time)
            if data and data.get("problems"):
                collected_problems["problems"].extend(data["problems"])
                print(
                    f"Collected {info['verified_num']:>3d} problems from {field_dir.name}")
            else:
                print(f"Collected   0 problems from {field_dir.name}")
            total_compared += info.get("compared_num", 0)

    verified_num = len(collected_problems["problems"])
    extra_info = {
        "extra_info": {
            "name": "theoretical_physics",
            "description": "collection of verified problems",
            "version": "1.0",
            "created_at": datetime.now().isoformat(),
            "source": "",
            "total_problems": verified_num
        }
    }
    collected_problems = collected_problems | extra_info

    print(f"Total problems compared: {total_compared}")
    print(f"Total problems collected: {verified_num}")

    # write the collected problem files
    output_problems_file = verified_path / f"problems-{verified_num}.json"
    with open(output_problems_file, "w", encoding="utf-8") as f:
        json.dump(collected_problems, f, indent=4, ensure_ascii=False)

    # Save the *new* latest timestamp for the next run
    with open(batch_time_file, "w", encoding="utf-8") as f:
        f.write(latest_batch_time.isoformat())
    print(f"Next run batch_time saved to {batch_time_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Compare JSON answers and collect problems')
    parser.add_argument('raw_dir', help='data/subject/raw directory containing field directories')
    parser.add_argument('-t', '--batch_time', type=str, default=None,
                        help='Batch submission time of raw data of the previous run (ISO format)')
    args = parser.parse_args()

    # manual mode: check if batch_time is valid (automatical mode is recommended)
    if args.batch_time:
        try:
            batch_time = datetime.fromisoformat(args.batch_time)
        except ValueError:
            sys.exit("Error: Invalid batch_time format. Please use ISO format (e.g., YYYY-MM-DDTHH:MM:SS)")
    else:
        batch_time = None

    # collect problems generation statistics ONLY
    # get_problem_statistics(args.raw_dir, batch_time)

    # collect problem and get the latest batch time for batch_time in next run for incremental update
    collect_all_problems(args.raw_dir, batch_time)
