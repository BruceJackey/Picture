import re
import io
import os
import sys
import json
import argparse
import contextlib
import subprocess
import numpy as np
from pathlib import Path
from datetime import datetime

from code_reward import extract_code, get_code_results, compare_list_result
import multiprocessing
from tqdm import tqdm
from functools import partial

def get_git_commit_hash(reward):
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%H", f"{reward}.py"],
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None

def extract_index(file: Path):
    m = re.match(r"solver_output(?:-([0-9]+))?\.json", file.name)
    if m and m.group(1):
        return int(m.group(1))
    return

# 修改函数签名，以接收 timeout 参数。
def verify_single_problem(problem_dir: Path, reward_version, timeout: int):
    log_path = problem_dir / "log.json"
    if not log_path.exists():
        return False, None
    try:
        with log_path.open("r", encoding="utf-8") as f:
            log = json.load(f)
    except json.JSONDecodeError:
        print(f"文件{log_path}不是有效的JSON文件，跳过处理。")
        return False, None
    verify_status = log.get("verify_status", [])

    generator_path = problem_dir / "generator_output.json"
    solvers_path = list(problem_dir.glob("solver_output-*.json"))

    cross_check_status = {}
    model_answer_flag = {}
    ground_truth_answer = None
    model_codes = {}

    if generator_path.exists() and solvers_path:
        with generator_path.open("r", encoding="utf-8") as f:
            generator_data = json.load(f)
        generator_code = generator_data.get("code")
        if not generator_code:
            print(f"Error: generator code missing or empty in {generator_path}")
            return False, None
        model_codes[0] = generator_code

        solvers_path.sort(key=extract_index)
        for solver_path in solvers_path:
            num = extract_index(solver_path)
            if num is None:
                print(f"Invalid solver file name format: {solver_path}")
                return False, None
            with solver_path.open("r", encoding="utf-8") as f:
                solver_data = json.load(f)
            solver_code = solver_data.get("code")
            if not solver_code:
                print(f"Error: solver code missing or empty in {solver_path}")
                return False, None
            model_codes[num] = solver_code

        for existing_verify in verify_status:
            current_answer_num = len(existing_verify.get("model_answers", {}))
            if (existing_verify.get("version") == reward_version and 
                current_answer_num == len(model_codes)):
                return True, existing_verify.get("ground_truth_answer")

        model_answer_flag = {k: False for k in model_codes}
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                # 将 timeout 参数传递给 get_code_results 调用。
                model_answers = {
                    k: get_code_results(language, code, timeout=timeout)
                    for k, code_block in model_codes.items()
                    for language, code in [extract_code(code_block)]
                } # <-- 此处已修改
        except Exception as e:
            print(f"Error: can't execute codes in {problem_dir}: {e}")
            model_answers = {k: None for k in model_codes}

        if all(v is None for v in model_answers.values()):
            for i in range(1, len(model_answers)):
                cross_check_status[i] = {}
                for j in range(i):
                    cross_check_status[i][j] = False
        else:
            try:
                for i in range(1, len(model_answers)):
                    cross_check_status[i] = {}
                    for j in range(i):
                        with contextlib.redirect_stdout(io.StringIO()):
                            reward = compare_list_result(model_answers[i], model_answers[j])
                        cross_check_status[i][j] = reward
            except Exception as e:
                print(f"Error in {problem_dir}: {e}")
                return False, None
            model_answers = clean_for_json(model_answers)
            if all(cross_check_status[i][j] for i in range(1, len(model_answers)) for j in range(i)):
                for k in model_answer_flag:
                    model_answer_flag[k] = True
                ground_truth_answer = model_answers[0]
        
        verify = {
            "version": reward_version,
            "verified_at": datetime.now().isoformat(),
            "cross_check_status": cross_check_status,
            "model_answers": model_answers,
            "model_answer_flag": model_answer_flag,
            "ground_truth_answer": ground_truth_answer
        }
    
        verify_status.append(verify)
        log["verify_status"] = verify_status

        safe_json_dump(log, log_path, ensure_ascii=False, indent=4)
        return True, ground_truth_answer
    else:
        return False, None

def safe_json_dump(data, filepath, **json_kwargs):
    # ... (此函数未改变)
    filepath = Path(filepath)
    tmp_path = filepath.with_suffix(filepath.suffix + '.tmp')
    try:
        with open(tmp_path, 'w', encoding=json_kwargs.get('encoding', 'utf-8')) as f:
            json.dump(data, f, **json_kwargs)
        os.replace(tmp_path, filepath)
    except Exception as e:
        print(f"[ERROR] Failed to dump JSON to {filepath}: {e}")
        if tmp_path.exists():
            tmp_path.unlink()
        raise

def clean_for_json(obj):
    # ... (此函数未改变)
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, complex):
        return {"real": obj.real, "imag": obj.imag}
    elif isinstance(obj, np.ndarray):
        return [clean_for_json(x) for x in obj.tolist()]
    elif isinstance(obj, (list, tuple, set)):
        return [clean_for_json(x) for x in obj]
    elif isinstance(obj, dict):
        return {k: clean_for_json(v) for k, v in obj.items()}
    else:
        return obj

def main():
    parser = argparse.ArgumentParser(description="Verify all problems in the raw directory using multiple CPUs.")
    parser.add_argument("raw_dir", type=str, nargs='?', default="raw", help="Path to the raw directory containing problems.")
    parser.add_argument("--reward", type=str, default="code_reward", help="Reward module name (default: code_reward).")
    parser.add_argument("--cpus", type=int, default=(os.cpu_count()), help="Number of CPU cores to use for verification.")
    # 为超时添加一个新的命令行参数。
    parser.add_argument("--timeout", type=int, default=10, help="Timeout in seconds for code execution.") # <-- 此处已添加
    args = parser.parse_args()
    raw_dir = Path(args.raw_dir)
    
    reward_version = get_git_commit_hash(args.reward)
    # 如果获取git hash失败，跳过写入
    if not reward_version:
        raise ValueError(f"Error: Failed to get reward commit hash, exit.")

    print("Collecting all problem directories...")
    all_problem_dirs = []
    topic_dirs = [d for d in raw_dir.iterdir() if d.is_dir()]
    for topic_dir in topic_dirs:
        problem_dirs = [d for d in topic_dir.iterdir() if d.is_dir()]
        all_problem_dirs.extend(problem_dirs)
    
    if not all_problem_dirs:
        print("No problems found to verify.")
        return

    print(f"Found {len(all_problem_dirs)} problems to verify across {len(topic_dirs)} topics.")

    total_all_count = 0
    total_success_count = 0

    # 使用 functools.partial 将固定的 reward_version 和 timeout 参数传递给工作函数。
    worker_func = partial(verify_single_problem, reward_version=reward_version, timeout=args.timeout) # <-- 此处已修改

    print(f"Starting verification using {args.cpus} CPU cores with a {args.timeout}s timeout...")
    with multiprocessing.Pool(processes=args.cpus) as pool:
        results_iterator = pool.imap_unordered(worker_func, all_problem_dirs)
        progress_bar = tqdm(results_iterator, total=len(all_problem_dirs), desc="Verifying problems")

        for status, ground_truth_answer in progress_bar:
            if status:
                total_all_count += 1
            if ground_truth_answer is not None:
                total_success_count += 1
    
    print("\nVerification finished.")
    print(f"Total checked: {total_all_count}, total passed: {total_success_count}")

if __name__ == "__main__":
    main()