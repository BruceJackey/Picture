import re
import io
import ast
import json
import argparse
import contextlib
import subprocess
import traceback
from pathlib import Path
from datetime import datetime
from TP_reward import compute_score, last_boxed_only_string, remove_boxed
from code_reward_batch import exec_language, extract_code
from collections import defaultdict
import asyncio
from importlib.metadata import version, PackageNotFoundError
import pandas as pd
import logging
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from db import Base, Problem, Solution, VerifyStatus, ExecStatus

def complex2dict(obj):
    """递归地把 list 里的复数转成 dict"""
    if isinstance(obj, complex):
        return {"real": obj.real, "imag": obj.imag}
    if isinstance(obj, set):
        return {"set": list(obj)}
    elif isinstance(obj, (list, tuple)):
        return [complex2dict(x) for x in obj]
    elif isinstance(obj, dict):
        return {k: complex2dict(v) for k, v in obj.items()}
    else:
        return obj

# 获取TP_reward文件最后一次提交的commit hash
def get_git_commit_hash(reward_path: str) -> str | None:
    reward_path = Path(reward_path).resolve()
    repo_path = reward_path.parent
    try:
        # 获取TP_reward.py文件最后一次提交的hash
        result = subprocess.run(
            ["git", "-C", repo_path, "log", "-1", "--format=%H", reward_path],
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        # 如果获取失败（比如不在git仓库中或git不可用），返回默认值
        return None

def get_verifier_version() -> str | None:
    try:
        return version("mcp_code_verifier")
    except PackageNotFoundError:
        return None

def has_none(obj):
    if isinstance(obj, (list, tuple, set)):
        return any(has_none(x) for x in obj)
    elif isinstance(obj, dict):
        return any(has_none(v) for v in obj.values())
    return obj is None

# 从solver_output-*.json文件中提取索引
def extract_index(file: Path):
    m = re.match(r"solver_output(?:-([0-9]+))?\.json", file.name)
    if m and m.group(1):
        return int(m.group(1))
    return None

def _load_and_check_json(path: Path):
    """Helper to check existence, load JSON, and handle errors."""
    if not path.exists():
#        print(f"Error: File not found: {path}")
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON file: {path}")
        return None

def string2list(answer: str) -> list:
    if answer:
        try:
            answer = answer.splitlines()[-1]
            answer = answer.replace("np.nan", "nan")
            answer = re.sub(r"np\.\w+\(([^)]+)\)", r"\1", answer)
            answer = answer.replace("true", "True").replace("false", "False").replace("nan", "None").strip()
            lst = ast.literal_eval(answer)
            return lst
        except:
            return answer.strip()
    else:
        return answer.strip()

def answer_check(a, b, tol=1e-6):
    # None 情况
    if a is None or b is None:
        return False

    # 数字比较
    if isinstance(a, (int, float, complex)) and isinstance(b, (int, float, complex)):
        return abs(a - b) <= tol

    # 布尔比较
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b

    # 字典比较
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return False
        return all(answer_check(a[k], b[k], tol) for k in a)

    # 列表/元组比较
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if len(a) != len(b):
            return False
        return all(answer_check(x, y, tol) for x, y in zip(a, b))

    # 其它类型（字符串等），直接严格相等
    return a == b

def update_log(problem_dir: Path, verify: dict):
    log_path = problem_dir / "log.json"
    log = _load_and_check_json(log_path)
    # verify_status = log.get("verify_status", [])
    verify_status = []
    verify_status.append(verify)
    log["verify_status"] = verify_status

    # 将验证结果写入log.json
    with log_path.open("w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=4)

def format_check(problem_dir: Path):
    # 1. Validate log and generator files (fatal errors)
    log_path = problem_dir / "log.json"
    if _load_and_check_json(log_path) is None:
        return False, False
    
    answers = []
    generator_path = problem_dir / "generator_output.json"
    generator_data = _load_and_check_json(generator_path)
    if generator_data is None:
        return False, False
    generator_answer = generator_data.get("answer")
    if generator_answer:
        answers.append(generator_answer)
    
    # 2. Find and process all solver files
    solvers_path = list(problem_dir.glob("solver_output-*.json"))
    if not solvers_path:
        return False, False
    
    solvers_path.sort(key=extract_index)
    for solver_path in solvers_path:
        num = extract_index(solver_path)
        if num is None:
            print(f"Error: Invalid solver file name format: {solver_path}")
            continue
        solver_data = _load_and_check_json(solver_path)
        if solver_data is None:
            continue
        solver_answer = solver_data.get("answer")
        if not solver_answer:
            continue
        answers.append(solver_answer)
    if len(answers) < 2:
        return False, False
    
    # 3. Final checks after processing solvers
    is_code = True
    for answer in answers:
        language, code = extract_code(answer)
        if not (language and code):
            is_code = False
            break
    return True, is_code

def collect_problem(raw_dir: list):
    problem_dirs_code = []
    problem_dirs_expr = []
    # 统计总的topic数量
    topic_dirs = [d for d in raw_dir.iterdir() if d.is_dir()]
    total_topics = len(topic_dirs)
    total_problems = 0
    for topic_dir in topic_dirs:
        if not topic_dir.is_dir():
            continue
        problem_dirs = [d for d in topic_dir.iterdir() if d.is_dir()]
        for problem_dir in problem_dirs:
            total_problems += 1
            format_pass, is_code = format_check(problem_dir)
            if format_pass:
                if is_code:
                    problem_dirs_code.append(problem_dir)
                else:
                    problem_dirs_expr.append(problem_dir)
            else:
                continue
    print(f"total {total_topics} topics {total_problems} problems, collect {len(problem_dirs_code)} code problems, {len(problem_dirs_expr)} expression problems")
    return problem_dirs_code, problem_dirs_expr

async def process_and_execute_codes(
        code_lists: list[str], batch_size: int, conda_env: str = None, timeout: int = 120,
        sandbox=False, image=None, machine_type="c4_m8_cpu") -> list:
    """
    Groups code by language, executes them in batches, and reassembles
    the results in the original order.
    """
    if not code_lists:
        return [], [], [], []
    if batch_size <= 0:
        raise ValueError("batch_size must be a positive integer.")
    # --- 1. Grouping Phase ---
    # Group codes by language while saving their original index.
    # defaultdict simplifies this: no need to check if a language key exists.
    grouped_codes = defaultdict(list)
    
    for index, raw_code in enumerate(code_lists):
        language, code = extract_code(raw_code)
        if language and code:
            # Store a tuple of (original_index, code_string)
            grouped_codes[language].append((index, code))

    # --- 2. Execution Phase ---
    # Initialize the final list with None placeholders.
    final_success = [False] * len(code_lists)
    final_results = [None] * len(code_lists)
    final_errors = [None] * len(code_lists)
    final_exec_time = [0] * len(code_lists)
    
    for language, jobs in grouped_codes.items():
        # Unzip the jobs into two lists: original indices and code strings
        original_indices = [job[0] for job in jobs]
        codes_to_run = [job[1] for job in jobs]
        
        all_success_for_lang = []
        all_results_for_lang = []
        all_errors_for_lang = []
        all_exec_time_for_lang = []
        # Loop through codes_to_run in chunks of batch_size
        tasks = []
        for i in range(0, len(codes_to_run), batch_size):
            code_chunk = codes_to_run[i:i + batch_size]
            
            # Execute the smaller chunk
            tasks.append(exec_language(
                code_chunk, language, conda_env=conda_env, timeout=timeout,
                sandbox=sandbox, image=image, machine_type=machine_type))

        if sandbox:
            results = await asyncio.gather(*tasks)
        else:
            results = [await task for task in tasks]

        for result in results:
            chunk_success, chunk_results, chunk_errors, chunk_exec_time = result
            
            # Add the results from the chunk to the list for this language
            if language == "python":
                chunk_results = [string2list(chunk_result) for chunk_result in chunk_results]
            all_results_for_lang.extend(chunk_results)
            all_errors_for_lang.extend(chunk_errors)
            all_success_for_lang.extend(chunk_success)
            all_exec_time_for_lang.extend(chunk_exec_time)
        
        # --- 3. Reassembly Phase ---
        # Place the results back into the final list at their original positions.
        for i, original_idx in enumerate(original_indices):
            final_success[original_idx] = all_success_for_lang[i]
            final_results[original_idx] = all_results_for_lang[i]
            final_errors[original_idx] = all_errors_for_lang[i]
            final_exec_time[original_idx] = all_exec_time_for_lang[i]

            
    return final_success, final_results, final_errors, final_exec_time

def crosscheck(results_list, success_list):
    cross_check_status = {}
    for i in range(1, len(results_list)):
        cross_check_status[i] = {}
        for j in range(i):
            cross_check_status[i][j] = success_list[i] and success_list[j] and answer_check(results_list[i], results_list[j])
    return cross_check_status

def verify_code_batch(
        problem_dirs: list, batch_size: int, conda_env: str = None, timeout: int = 120,
        sandbox=False, image=None, machine_type="c4_m8_cpu"):
    # reward version
    reward_version = get_verifier_version()

    # collect code
    success_count = 0
    code_lists = []
    num_code_per_problem_list = []
    for problem_dir in problem_dirs:
        number_code = 0
        generator_data = _load_and_check_json(problem_dir / "generator_output.json")
        generator_answer = generator_data.get("answer")
        if generator_answer:
            code_lists.append(generator_answer)
            number_code += 1

        solvers_path = list(problem_dir.glob("solver_output-*.json"))
        solvers_path.sort(key=extract_index)
        for solver_path in solvers_path:
            solver_data = _load_and_check_json(solver_path)
            solver_answer = solver_data.get("answer")
            code_lists.append(solver_answer)
            number_code += 1
        num_code_per_problem_list.append(number_code)
    
    # batch exec code per language
    success_list, results_list, errors_list, exec_list = asyncio.run(process_and_execute_codes(
        code_lists, batch_size, conda_env=conda_env, timeout=timeout,
        sandbox=sandbox, image=image, machine_type=machine_type))

    # cross check and update log file
    results_start_index = 0
    for idx, problem_dir in enumerate(problem_dirs):
        number_code = num_code_per_problem_list[idx]
        results_end_index = results_start_index + number_code
        model_answers = code_lists[results_start_index:results_end_index]
        problem_results_slice = results_list[results_start_index:results_end_index]
        problem_errors_slice = errors_list[results_start_index:results_end_index]
        success_list_slice = success_list[results_start_index:results_end_index]
        exec_list_slice =  exec_list[results_start_index:results_end_index]
        results_start_index = results_end_index

        model_answer_flag = {k: False for k in range(len(model_answers))}
        ground_truth_answer = None
        cross_check_status = crosscheck(problem_results_slice, success_list_slice)
        if all(cross_check_status[i][j] for i in range(1, len(problem_results_slice)) for j in range(i)):
            success_count += 1
            model_answer_flag = {k: True for k in range(len(model_answers))}
            ground_truth_answer = problem_results_slice[0]
    
        try:
            verify = {
            "version": reward_version,
            "verified_at": datetime.now().isoformat(),
            "cross_check_status": cross_check_status,
            "model_answers": {idx: complex2dict(answer) for idx, answer in enumerate(problem_results_slice)}, # this is exec result
#            "codes": model_answers, # this is extracted code
            "model_errors": {i: error for i, error in enumerate(problem_errors_slice)},
            "success_flag": {i: success for i, success in enumerate(success_list_slice)},
            "model_answer_flag": model_answer_flag,
            "code_exec_time": {idx: exec_time for idx, exec_time in enumerate(exec_list_slice)},
            "ground_truth_answer": complex2dict(ground_truth_answer)
            }
            update_log(problem_dir, verify)
        except Exception as e:
            print(f'{problem_dir}的log有问题：{e}')
    print(f"总共验证了 {len(problem_dirs)} code problems, 通过的数量为{success_count}")

def verify_expr(problem_dirs: list):
    # reward version
    reward_version = get_git_commit_hash("TP_reward.py")

    # collect code
    current_progress = 0
    success_count = 0
    total_problems = len(problem_dirs)
    for problem_dir in problem_dirs:
        current_progress += 1

        generator_data = _load_and_check_json(problem_dir / "generator_output.json")
        generator_answer = generator_data.get("answer")
        solvers_path = list(problem_dir.glob("solver_output-*.json"))
        solvers_path.sort(key=extract_index)
        solver_answers = []
        for solver_path in solvers_path:
            solver_data = _load_and_check_json(solver_path)
            solver_answer = solver_data.get("answer")
            solver_answers.append(solver_answer)
        model_answers = {0: generator_answer, **{idx+1: answer for idx, answer in enumerate(solver_answers)}}
        try:
            model_answer_refine = {k: remove_boxed(last_boxed_only_string(v)) for k, v in model_answers.items()}
        except Exception as e:
            print(f"Error: can't extract answers in {problem_dir}: {e}")
            continue
        cross_check_status = {}
        ground_truth_answer = None
        model_answer_flag = {k: False for k in model_answers}
        try:
            for i in range(1, len(model_answers)):
                cross_check_status[i] = {}
                for j in range(i):
                    with contextlib.redirect_stdout(io.StringIO()):
                        reward = compute_score("theoretical_physics", model_answers[i], model_answer_refine[j])
                    cross_check_status[i][j] = reward["acc"]
        except Exception as e:
            print(f"Error in {problem_dir}: {e}")
            continue
        if all(cross_check_status[i][j] for i in range(1, len(model_answers)) for j in range(i)):
            success_count += 1
            for k in model_answers:
                model_answer_flag[k] = True
            ground_truth_answer = model_answer_refine[0]

        try:
            verify = {
                "version": reward_version,
                "verified_at": datetime.now().isoformat(),
                "cross_check_status": cross_check_status,
                "model_answers": model_answer_refine,
                "model_answer_flag": model_answer_flag,
                "ground_truth_answer": ground_truth_answer
            }
            update_log(problem_dir, verify)
        except Exception as e:
            print(f"{problem_dir}的log.json有问题：{e}")
    print(f"总共验证了 {len(problem_dirs)} expr problems, 通过的数量为{success_count}")


def summary_code_verification(raw_dir: Path):
    summary_list = []
    topic_dirs = [d for d in raw_dir.iterdir() if d.is_dir()]
    for topic_dir in topic_dirs:
        code_problems_count = 0
        success_count = 0
        fail_count = 0
        invalid_count = 0
        error_count = 0
        inconsistent_count = 0
        exec_time = []
        problem_dirs = [d for d in topic_dir.iterdir() if d.is_dir()]
        for problem_dir in problem_dirs:
            generator_path = problem_dir / "generator_output.json"
            log_path = problem_dir / "log.json"
            log = _load_and_check_json(log_path)
            if not (generator_path.is_file() and log):
                continue
            if log["answer_type"] != "code":
                continue
            code_problems_count += 1
            format_pass, is_code = format_check(problem_dir)
            if not format_pass:
                fail_count += 1
            elif not is_code:
                invalid_count += 1
            elif "verify_status" in log:
                status = log["verify_status"][0]
                if all(status["model_answer_flag"].values()):
                    success_count += 1
                else:
                    if all(status["success_flag"].values()):
                        inconsistent_count += 1
                    else:
                        error_count += 1
                exec_time.extend(status["code_exec_time"].values())

        summary = {
            "name": topic_dir.name,
            "code_problems_count": code_problems_count,
            "success_count": success_count,
            "fail_count": fail_count,
            "invalid_count": invalid_count,
            "error_count": error_count,
            "inconsistent_count": inconsistent_count,
            "avg_exec_time": sum(exec_time)/len(exec_time) if exec_time else 0.0,
        }
        with open(topic_dir / "summary.json", "w") as f:
            json.dump(summary, f, indent=4)
        summary_list.append(summary)
    df = pd.DataFrame(summary_list)
    df.loc['summary'] = df.sum()
    df.loc["summary", "name"] = "summary"
    df.insert(7, "success_rate", df["success_count"] / df["code_problems_count"])
    df.loc["summary", "avg_exec_time"] /= len(df) - 1
    df.to_csv(raw_dir / "summary.csv", index=False, sep="\t")


def insert_db(raw_dir: Path, tool_name, image, tool_unique_key=None):
    topic_dirs = [d for d in raw_dir.iterdir() if d.is_dir()]
    db = create_engine(os.getenv("QA_DB_URL"))
    Base.metadata.reflect(bind=db)
    Session = sessionmaker(db)
    for topic_dir in topic_dirs:
        problem_dirs = [d for d in topic_dir.iterdir() if d.is_dir()]
        for problem_dir in problem_dirs:
            generator_path = problem_dir / "generator_output.json"
            log_path = problem_dir / "log.json"
            log = _load_and_check_json(log_path)
            if not (generator_path.is_file() and log):
                continue
            if log["answer_type"] != "code":
                continue
            generator_data = _load_and_check_json(generator_path)
            solutions = []
            verify_status = VerifyStatus.unverified
            format_pass, is_code = format_check(problem_dir)
            if not format_pass:
                verify_status = VerifyStatus.solver_failed
            elif not is_code:
                verify_status = VerifyStatus.problem_invalid
            else:
                solvers_path = list(problem_dir.glob("solver_output-*.json"))
                solvers_path.sort(key=extract_index)
                for solver_path in solvers_path:
                    solver_data = _load_and_check_json(solver_path)
                    solutions.append(Solution(
                        solution=solver_data.get("solution"),
                        answer=solver_data.get("answer"),
                        code=solver_data.get("code"),
                        model=solver_data.get("model"),
                    ))
                    for solver in log["solver_agent"]:
                        if solver["model"] == solver_data.get("model"):
                            solutions[-1].session_id = solver.get("session_id")
                            break
                if "verify_status" in log:
                    status = log["verify_status"][0]
                    for k, v in status["success_flag"].items():
                        solutions[int(k)].exec_status = ExecStatus.succeeded if v else ExecStatus.failed
                    for k, v in status["model_answers"].items():
                        solutions[int(k)].result = json.dumps(v)[:1024]
                    for k, v in status["model_errors"].items():
                        solutions[int(k)].error = v[:1024]
                    for k, v in status["code_exec_time"].items():
                        solutions[int(k)].exec_time = v
                    if all(status["model_answer_flag"].values()):
                        verify_status = VerifyStatus.succeeded
                    else:
                        if all(status["success_flag"].values()):
                            verify_status = VerifyStatus.inconsistent
                        else:
                            verify_status = VerifyStatus.exec_error
            problem = Problem(
                tool_name=tool_name,
                image=image,
                tool_unique_key=tool_unique_key,
                tool_field=raw_dir.parent.name,
                tool_topic=log["field"],
                task_id=generator_data["task_id"],
                difficulty=log["difficulty"],
                thumbnail=log["thumbnail"],
                problem=generator_data["problem"],
                score=log.get("assessor", {}).get("score", 0),
                verify_status=verify_status,
            )
            with Session() as session:
                problems = session.query(Problem).filter_by(
                    tool_field=problem.tool_field,
                    tool_topic=problem.tool_topic,
                    task_id=problem.task_id,
                ).all()
                if problems:
                    logging.warning("Skip insert problem (field: %s, topic: %s, task_id: %s)" % (
                        problem.tool_field, problem.tool_topic, problem.task_id))
                else:
                    try:
                        session.add(problem)
                        session.flush()
                        problem_id = problem.id
                        for solution in solutions:
                            solution.problem_id = problem_id
                            session.add(solution)
                        session.flush()
                        session.commit()
                    except Exception:
                        logging.error("Failed to insert problem (field: %s, topic: %s, task_id: %s)" % (
                            problem.tool_field, problem.tool_topic, problem.task_id))
                        traceback.print_exc()


def verify_single_field(
        raw_dir: Path, conda_env: str = None, batch_size: int = 1000, timeout: int = 120,
        sandbox=False, image=None, machine_type="c4_m8_cpu"):
    problem_dirs_code, problem_dirs_expr = collect_problem(raw_dir)
    verify_code_batch(
        problem_dirs_code, batch_size, conda_env=conda_env, timeout=timeout,
        sandbox=sandbox, image=image, machine_type=machine_type)
    summary_code_verification(raw_dir)
    # verify_expr(problem_dirs_expr)

    

def main():
    parser = argparse.ArgumentParser(description="Verify all problems in the raw directory.")
    parser.add_argument("raw_dir", type=str, nargs='?', default="raw", help="Path to the raw directory containing problems.")
    parser.add_argument("--conda_env", type=str, default=None, help="Conda environment name to execute code in.")
    parser.add_argument("-b", "--batch_size", type=int, default=1000, help="Batch size")
    parser.add_argument("-t", "--timeout", type=int, default=120, help="Timeout")
    parser.add_argument("-s", "--sandbox", action="store_true", help="Use sandbox")
    parser.add_argument("-i", "--image", type=str, default=None, help="Image for sandbox")
    parser.add_argument("-c", "--machine_type", type=str, default="c4_m8_cpu", help="Machine type for sandbox")
    args = parser.parse_args()
    raw_dir = Path(args.raw_dir)
    verify_single_field(
        raw_dir, conda_env=args.conda_env, batch_size=args.batch_size, timeout=args.timeout,
        sandbox=args.sandbox, image=args.image, machine_type=args.machine_type)

if __name__ == "__main__":
    main()
