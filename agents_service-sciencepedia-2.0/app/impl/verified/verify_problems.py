import re
import io
import sys
import json
import argparse
import contextlib
import subprocess
from pathlib import Path
from datetime import datetime
from TP_reward import compute_score, last_boxed_only_string, remove_boxed

# 获取TP_reward文件最后一次提交的commit hash
def get_git_commit_hash():
    try:
        # 获取TP_reward.py文件最后一次提交的hash
        result = subprocess.run(
            ["git", "log", "-1", "--format=%H", "TP_reward.py"],
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        # 如果获取失败（比如不在git仓库中或git不可用），返回默认值
        return None

# 从solver_output-*.json文件中提取索引
def extract_index(file: Path):
    m = re.match(r"solver_output(?:-([0-9]+))?\.json", file.name)
    if m and m.group(1):
        return int(m.group(1))
    return

def verify_single_problem(problem_dir: Path, reward_version):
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
    model_answers = {}
    model_answer_flag = {}
    ground_truth_answer = None

    # 仅当存在 generator_output.json 且至少有一个 solver_output-*.json 时才进行验证
    if generator_path.exists() and solvers_path:
        # 读取generator_output.json中的answer
        with generator_path.open("r", encoding="utf-8") as f:
            generator_data = json.load(f)
        generator_answer = generator_data.get("answer")
        if not generator_answer:
            print(f"Error: generator answer missing or empty in {generator_path}")
            return False, None
        model_answers[0] = generator_answer

        # 读取solver_output-*.json文件中的answer
        solvers_path.sort(key=extract_index)
        for solver_path in solvers_path:
            num = extract_index(solver_path)
            if num is None:
                print(f"Invalid solver file name format: {solver_path}")
                return False, None
            with solver_path.open("r", encoding="utf-8") as f:
                solver_data = json.load(f)
            solver_answer = solver_data.get("answer")
            if not solver_answer:
                print(f"Error: solver answer missing or empty in {solver_path}")
                return False, None
            model_answers[num] = solver_answer

        model_answer_flag = {k: False for k in model_answers}
        try:
            model_answer_refine = {k: remove_boxed(last_boxed_only_string(v)) for k, v in model_answers.items()}
        except Exception as e:
            print(f"Error: can't extract answers in {problem_dir}: {e}")
            return False, None
        
        # 检查是否已存在相同version和model_answers的记录
        # 将model_answers的键统一转换为字符串以便比较
        verify_model_answers_str = {str(k): v for k, v in model_answer_refine.items()}
    
        for existing_verify in verify_status:
            existing_model_answers = existing_verify.get("model_answers", {})
            existing_model_answers_str = {str(k): v for k, v in existing_model_answers.items()}
        
            # 检查完全相同的记录
            if (existing_verify.get("version") == reward_version and 
                existing_model_answers_str == verify_model_answers_str):
                # 如果已存在相同记录，跳过添加
                return True, existing_verify.get("ground_truth_answer")
        
            # 检查值集合相同但键顺序不同的情况
            if (existing_verify.get("version") == reward_version and 
                set(existing_model_answers_str.values()) == set(verify_model_answers_str.values()) and
                existing_model_answers_str != verify_model_answers_str):
                # 值集合相同但键顺序不同，输出警告并跳过
                print(f"Warning: Same answer set with different key order in {problem_dir}")
                print(f"  Existing: {existing_model_answers_str}")
                print(f"  Current:  {verify_model_answers_str}")
                return True, existing_verify.get("ground_truth_answer")

        # 比较不同的answer是否匹配
        try:
            for i in range(1, len(model_answers)):
                cross_check_status[i] = {}
                for j in range(i):
                    with contextlib.redirect_stdout(io.StringIO()):
                        reward = compute_score("theoretical_physics", model_answers[i], model_answers[j])
                    cross_check_status[i][j] = reward["acc"]
        except Exception as e:
            print(f"Error in {problem_dir}: {e}")
            return False, None
        if all(cross_check_status[i][j] for i in range(1, len(model_answers)) for j in range(i)):
            for k in model_answer_flag:
                model_answer_flag[k] = True
            ground_truth_answer = model_answers[0]

        verify = {
            "version": reward_version,
            "verified_at": datetime.now().isoformat(),
            "cross_check_status": cross_check_status,
            "model_answers": model_answer_refine,
            "model_answer_flag": model_answer_flag,
            "ground_truth_answer": ground_truth_answer
        }
    
        verify_status.append(verify)
        log["verify_status"] = verify_status

        # 将验证结果写入log.json
        with log_path.open("w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=4)
        return True, ground_truth_answer
    else:
        return False, None

def main():
    parser = argparse.ArgumentParser(description="Verify all problems in the raw directory.")
    parser.add_argument("raw_dir", type=str, nargs='?', default="raw", help="Path to the raw directory containing problems.")
    args = parser.parse_args()
    raw_dir = Path(args.raw_dir)
    
    reward_version = get_git_commit_hash()
    # 如果获取git hash失败，跳过写入
    if not reward_version:
        raise ValueError(f"Error: Failed to get TP_reward commit hash, exit.")

    # 统计总的topic数量
    topic_dirs = [d for d in raw_dir.iterdir() if d.is_dir()]
    total_topics = len(topic_dirs)
    current_topic = 0
    total_all_count = 0
    total_success_count = 0

    for topic_dir in topic_dirs:
        current_topic += 1
        if not topic_dir.is_dir():
            continue
        
        # 统计当前topic下的problem目录数量
        problem_dirs = [d for d in topic_dir.iterdir() if d.is_dir()]
        total_problems = len(problem_dirs)
        
        if total_problems == 0:
            continue
            
        all_count = 0
        success_count = 0
        current_progress = 0
        
        # 预先计算最大数字位数，避免在循环中重复计算
        max_problem_digits = len(str(max([int(d.name) for d in problem_dirs if d.name.isdigit()], default=999)))
        max_progress_digits = len(str(total_problems))
        
        for problem_dir in problem_dirs:
            current_progress += 1
            
            # 显示进度信息（覆盖上一行）
            progress_percent = (current_progress / total_problems) * 100
            progress_bar_length = 30
            filled_length = int(progress_bar_length * current_progress // total_problems)
            bar = '█' * filled_length + '░' * (progress_bar_length - filled_length)
            
            # 使用单行显示所有进度信息，固定数字宽度避免抖动
            progress_line = f"({current_topic}/{total_topics}) {topic_dir.name}: {problem_dir.name:>{max_problem_digits}} [{bar}] {progress_percent:3.1f}% ({current_progress:>{max_progress_digits}}/{total_problems})"
            
            # 捕获 verify_single_problem 的输出
            old_stdout = sys.stdout
            old_stderr = sys.stderr
            captured_output = io.StringIO()
            sys.stdout = captured_output
            sys.stderr = captured_output  # 也重定向 stderr
            
            try:
                # 获取比较是否成功
                status, ground_truth_answer = verify_single_problem(problem_dir, reward_version)
                if status:
                    all_count += 1
                if ground_truth_answer:
                    success_count += 1
            finally:
                # 恢复标准输出和标准错误
                sys.stdout = old_stdout
                sys.stderr = old_stderr
                
                # 检查是否有输出内容
                output_content = captured_output.getvalue()
                if output_content.strip():
                    # 有输出内容：先清除当前行，输出内容，然后显示进度条
                    sys.stdout.write(f"\r{' ' * 200}\r")
                    print(output_content.strip())
                    sys.stdout.write(progress_line)
                    sys.stdout.flush()
                else:
                    # 没有输出内容：直接更新进度条（使用 \r 回到行首覆盖）
                    sys.stdout.write(f"\r{progress_line}")
                    sys.stdout.flush()
        total_all_count += all_count
        total_success_count += success_count
        
        # 完成后清除进度条并输出最终结果
        sys.stdout.write(f"\r{' ' * 200}\r")  # 清除进度条
        print(f"✅ 在{topic_dir.name}中, 能验证的数量为：{all_count}，通过的数量为:{success_count}")
    print(f"✅ 总共验证了 {total_all_count} 个题目，其中通过的数量为: {total_success_count}")

if __name__ == "__main__":
    main()