import json
import asyncio
import argparse
import multiprocessing as mp
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
from collections import defaultdict
import time
import os
from random import shuffle

from .utils import load_config

from google.adk import Runner
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import DatabaseSessionService, InMemorySessionService
from google.adk.sessions import Session
from google.genai import types

from .llm_config import create_default_config
from .agent import init_generator_agent
from .agent import init_solver_agent
from .agent import init_assessor_agent

async def run_prompt(runner, session: Session, new_message: str):
    content = types.Content(
        role="user", parts=[types.Part.from_text(text=new_message)]
    )
    print("** User says:", content.model_dump(exclude_none=True))
    async for event in runner.run_async(
        user_id=session.user_id,
        session_id=session.id,
        new_message=content,
    ):
        if event.content and event.content.parts and event.content.parts[0].text:
            print(f"** {event.author}: {event.content.parts[0].text}")

def get_worker_agent(agent_type: str, config, llm_config):
    """Factory function to create the appropriate worker agent"""
    agent_map = {
        'generator': lambda: init_generator_agent(config, llm_config),
        'solver': lambda: init_solver_agent(config, llm_config),
        'assessor': lambda: init_assessor_agent(config, llm_config),
    }
    if agent_type not in agent_map:
        raise ValueError(f"Unknown agent type: {agent_type}. Choose from: {list(agent_map.keys())}")

    return agent_map[agent_type]()

def get_generator_missing_problems(problems_dir):
    subject_dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for log_file in problems_dir.rglob("log.json"):
        generator_file = log_file.parent / "generator_output.json"
        if not generator_file.exists():
            parts = log_file.parts
            try:
                raw_index = parts.index("raw")
                subject_path = Path(*parts[:raw_index - 1])
                subject = parts[raw_index - 1]
                problem_num = parts[raw_index + 2]
                with log_file.open("r", encoding="utf-8") as f:
                    log_data = json.load(f)
                answer_type = log_data.get("answer_type")
                field = log_data.get("field")
                log_data["task_id"] = problem_num
                subject_dict[subject][field][answer_type].append(log_data)
            except (ValueError, IndexError, json.JSONDecodeError):
                print(f"Skipping file with unexpected structure: {log_file}")
                continue
    missing_problems = {
        subject: {field: dict(difficulties) for field, difficulties in fields.items()}
        for subject, fields in subject_dict.items()
    }
    return subject_path, missing_problems

def get_solver_missing_problems(problems_dir, model):
    subject_dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for log_file in problems_dir.rglob("log.json"):
        generator_file = log_file.parent / "generator_output.json"
        if generator_file.exists():
            with log_file.open("r", encoding="utf-8") as f:
                log_data = json.load(f)
            models = [solver["model"] for solver in log_data.get("solver_agent", [])]
            models.append(log_data.get("generator_agent", {}).get("model"))
            if model not in models:
                parts = log_file.parts
                try:
                    raw_index = parts.index("raw")
                    subject_path = Path(*parts[:raw_index - 1])
                    subject = parts[raw_index - 1]
                    problem_num = parts[raw_index + 2]
                    answer_type = log_data.get("answer_type")
                    topic = log_data.get("field")
                    log_data["task_id"] = problem_num
                    subject_dict[subject][topic][answer_type].append(log_data)
                except (ValueError, IndexError, json.JSONDecodeError):
                    print(f"Skipping file with unexpected structure: {log_file}")
                    continue
    missing_problems = {
        subject: {topic: dict(difficulties) for topic, difficulties in topics.items()}
        for subject, topics in subject_dict.items()
    }
    return subject_path, missing_problems

def get_assessor_missing_problems(problems_dir):
    subject_dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for log_file in problems_dir.rglob("log.json"):
        generator_file = log_file.parent / "generator_output.json"
        if generator_file.exists():
            parts = log_file.parts
            try:
                raw_index = parts.index("raw")
                subject_path = Path(*parts[:raw_index - 1])
                subject = parts[raw_index - 1]
                problem_num = parts[raw_index + 2]
                with log_file.open("r", encoding="utf-8") as f:
                    log_data = json.load(f)
                if "assessor" not in log_data:
                    answer_type = log_data.get("answer_type")
                    field = log_data.get("field")
                    log_data["task_id"] = problem_num
                    subject_dict[subject][field][answer_type].append(log_data)
            except (ValueError, IndexError, json.JSONDecodeError):
                print(f"Skipping file with unexpected structure: {log_file}")
                continue
    missing_problems = {
        subject: {field: dict(difficulties) for field, difficulties in fields.items()}
        for subject, fields in subject_dict.items()
    }
    return subject_path, missing_problems

def generate_bfs_problem_queue(subject_path, missing_problems):
    """生成按广度优先排序的单个题目列表"""
    problem_queue = []
    
    remaining = True
    while remaining:
        remaining = False
        for subject, fields in missing_problems.items():
            for field, difficulties in fields.items():
                for answer_type, problems in difficulties.items():
                    if problems and answer_type in ["code", "calculation", "multiple_choice"]:
                        problem = problems.pop(0)
                        problem_info = {
                            "subject_path": subject_path,
                            "subject": subject,
                            "field": field,
                            "answer_type": answer_type,
                            "problem_num": problem["task_id"],
                        }
                        if "generator_extra_instruction" in problem:
                            problem_info["generator_extra_instruction"] = problem["generator_extra_instruction"]
                        problem_queue.append(problem_info)
                        remaining = True
    
    return problem_queue

async def process_problem(problem_info, agent_type, model_path, llm_config, session_service,  tool_name, tool_version,artifact_service):
    """处理单个题目"""
    try:
        print(f"🔄 Processing: {problem_info['subject']}/{problem_info['field']}/{problem_info['answer_type']}/{problem_info['problem_num']}")
        
        config = {
            "model_path": model_path,
            "subject_path": problem_info["subject_path"],
            "subject": problem_info["subject"], 
            "field": problem_info["field"],
            "answer_type": problem_info["answer_type"],
            "problem_num": problem_info["problem_num"],
            "education_level": "graduate" if problem_info["subject"].endswith("_graduate") else "undergraduate",
            "k": 1,
            "instruction_type": "general_python",
            "planner_extra_instruction": problem_info.get("planner_extra_instruction", "Please cover a diverse topics related to it."),
            "generator_extra_instruction": problem_info.get("generator_extra_instruction", "Please ensure the developed problem is unfamiliar to you."),
            "tool_name": tool_name,
            "tool_version": tool_version,
        }
        
        worker_agent = get_worker_agent(agent_type, config, llm_config)
        
        app_name = "problem_curator"
        user_id = agent_type
        
        session = await session_service.create_session(
            app_name=app_name,
            user_id=user_id,
            state={
                "agent_type": agent_type,
                "work_state": "running",
                "worker_type": agent_type,
            }
        )
        print("session_id", session.id)
        
        runner = Runner(
            app_name=app_name,
            agent=worker_agent,
            artifact_service=artifact_service,
            session_service=session_service,
        )
        
        await run_prompt(runner, session, "start")
        
        print(f"✅ Completed: {problem_info['subject']}/{problem_info['field']}/{problem_info['answer_type']}/{problem_info['problem_num']}")
        return True
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        with open("err.log", "a") as f:
            f.write(f"Error processing {problem_info['subject']}/{problem_info['field']}/{problem_info['answer_type']}/{problem_info['problem_num']}: {e}\n")
        print(f"❌ Error processing {problem_info['subject']}/{problem_info['field']}/{problem_info['answer_type']}/{problem_info['problem_num']}: {e}")
        return False

async def process_chunk(chunk, agent_type, model_path, process_id,  tool_name, tool_version, max_concurrent=50):
    """单个进程处理一批题目"""
    print(f"🚀 Process {process_id} starting with {len(chunk)} problems")
    print(f"   📊 Process {process_id}: 最多同时处理 {max_concurrent} 个题目")
    print(f"   📁 Process {process_id}: 独立的文件I/O系统，避免全局瓶颈")

    session_db_url = os.getenv("AGENT_SESSION_DB_URL")
    if session_db_url:
        session_service = DatabaseSessionService(session_db_url)
    else:
        session_service = InMemorySessionService()
    artifact_service = InMemoryArtifactService()
    llm_config = create_default_config(config_path=model_path)
    
    # 这个semaphore只控制当前进程内的并发数
    semaphore = asyncio.Semaphore(max_concurrent)
    active_tasks = 0
    max_active_seen = 0
    api_call_times = []
    completed_count = 0
    failed_count = 0
    
    # 统计监控
    last_report_time = time.time()
    last_completed_count = 0
    
    async def report_progress():
        """定期报告进度的协程"""
        nonlocal last_report_time, last_completed_count
        
        while completed_count + failed_count < len(chunk):
            await asyncio.sleep(30)  # 每30秒报告一次
            
            current_time = time.time()
            time_elapsed = current_time - last_report_time
            current_completed = completed_count + failed_count
            recent_completed = current_completed - last_completed_count
            
            if time_elapsed > 0:
                current_speed = recent_completed / time_elapsed
                overall_speed = current_completed / (current_time - start_time) if current_time > start_time else 0
                
                progress_pct = current_completed / len(chunk) * 100
                eta_seconds = (len(chunk) - current_completed) / overall_speed if overall_speed > 0 else float('inf')
                eta_hours = eta_seconds / 3600
                
                avg_api_time = sum(api_call_times[-100:]) / min(100, len(api_call_times)) if api_call_times else 0
                actual_concurrency = len([t for t in api_call_times[-100:] if t > 0]) / min(30, time_elapsed) if time_elapsed > 0 else 0
                efficiency = actual_concurrency / max_concurrent * 100 if max_concurrent > 0 else 0
                
                print(f"📈 Process {process_id} - 进度报告:")
                print(f"   完成: {current_completed}/{len(chunk)} ({progress_pct:.1f}%)")
                print(f"   成功: {completed_count}, 失败: {failed_count}")
                print(f"   当前活跃: {active_tasks}/{max_concurrent}, 最高: {max_active_seen}")
                print(f"   当前速度: {current_speed:.2f} 题/秒, 总体速度: {overall_speed:.2f} 题/秒")
                print(f"   平均API时间: {avg_api_time:.2f}秒, 并发效率: {efficiency:.1f}%")
                print(f"   预计剩余: {eta_hours:.1f} 小时")
                print(f"   ─────────────────────────────────")
            
            last_report_time = current_time
            last_completed_count = current_completed
    
    async def worker_task(problem_info):
        nonlocal active_tasks, max_active_seen, completed_count, failed_count
        async with semaphore:
            active_tasks += 1
            current_active = active_tasks
            max_active_seen = max(max_active_seen, current_active)
            
            # 记录API调用时间
            api_start = time.time()
            
            try:
                result = await process_problem(
                    problem_info, agent_type, model_path, llm_config,
                    session_service, tool_name,tool_version,artifact_service
                )
                
                api_time = time.time() - api_start
                api_call_times.append(api_time)
                
                if result:
                    completed_count += 1
                else:
                    failed_count += 1
                
                return result
            except Exception as e:
                api_time = time.time() - api_start
                api_call_times.append(api_time)
                failed_count += 1
                return False
            finally:
                active_tasks -= 1
    
    start_time = time.time()
    print(f"   ⚡ Process {process_id}: 创建 {len(chunk)} 个协程任务")
    
    # 启动进度报告协程
    progress_task = asyncio.create_task(report_progress())
    
    # 创建工作任务
    tasks = [worker_task(problem) for problem in chunk]
    
    # 等待所有任务完成
    try:
        results = await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        # 取消进度报告
        progress_task.cancel()
        try:
            await progress_task
        except asyncio.CancelledError:
            pass
    
    success_count = sum(1 for r in results if r is True)
    failed_count = len(results) - success_count
    elapsed = time.time() - start_time
    
    # 计算并发效率统计
    avg_api_time = sum(api_call_times) / len(api_call_times) if api_call_times else 0
    actual_concurrency = len(api_call_times) / elapsed if elapsed > 0 else 0
    
    print(f"🏁 Process {process_id} finished: {success_count} success, {failed_count} failed, {elapsed:.1f}s")
    print(f"   📊 Process {process_id}: 最高同时活跃 {max_active_seen}, 平均API时间 {avg_api_time:.2f}s")
    print(f"   📈 Process {process_id}: 实际并发度 {actual_concurrency:.1f}, 效率 {actual_concurrency/max_concurrent*100:.1f}%")
    
    return {
        "process_id": process_id, 
        "success": success_count, 
        "failed": failed_count, 
        "elapsed": elapsed,
        "max_active": max_active_seen,
        "avg_api_time": avg_api_time,
        "actual_concurrency": actual_concurrency,
        "efficiency": actual_concurrency/max_concurrent*100 if max_concurrent > 0 else 0
    }

def run_chunk_in_process(args):
    """在子进程中运行chunk处理"""
    chunk, agent_type, model_path, process_id, tool_name, tool_version, max_concurrent = args
    try:
        return asyncio.run(process_chunk(chunk, agent_type, model_path, process_id, tool_name, tool_version, max_concurrent))
    except Exception as e:
        print(f"❌ Process {process_id} error: {e}")
        return {"process_id": process_id, "success": 0, "failed": len(chunk), "elapsed": 0, "error": str(e)}

def split_into_chunks(problem_list, num_processes):
    """将题目列表分割成多个chunks"""
    chunk_size = len(problem_list) // num_processes
    chunks = []
    
    for i in range(num_processes):
        start_idx = i * chunk_size
        if i == num_processes - 1:  # 最后一个chunk包含剩余的所有题目
            end_idx = len(problem_list)
        else:
            end_idx = (i + 1) * chunk_size
        
        chunks.append(problem_list[start_idx:end_idx])
    
    return chunks

def main():
    parser = argparse.ArgumentParser(description="Problem Curator - Multiprocess Version")
    parser.add_argument(
        '-a', '--agent',
        choices=['generator', 'solver', 'assessor'],
        default='generator',
        help='Specify which worker agent to use (default: generator)'
    )
    parser.add_argument(
        '-m', '--model', 
        default="problem_curator/configs/model_config.json",
        help='Path to the model configuration file.'
    )
    parser.add_argument(
        '-p', '--processes',
        type=int,
        default=3,
        help='Number of processes to use (default: 4)'
    )
    parser.add_argument(
        '-c', '--concurrent',
        type=int,
        default=100,
        help='Max concurrent tasks per process (default: 50, 建议自部署模型使用10-20)'
    )
    parser.add_argument(
        '-t', '--tool_name',
        type=str,
        default="",
        help="Name of the tool being used"
    )
    parser.add_argument(
        '-v', '--tool_version',
        type=str,
        default="",
        help="Version of the tool being used"
    )
    parser.add_argument(
        "subject_dir",
        type=Path,
        help="Path to the subject directory containing problems"
    )
    args = parser.parse_args()

    print(f"Using {args.agent} agent")
    print(f"📊 并发配置:")
    print(f"   进程数: {args.processes}")
    print(f"   每进程并发数: {args.concurrent}")
    print(f"   理论最大并发: {args.processes} × {args.concurrent} = {args.processes * args.concurrent}")
    print(f"   实际意义: {args.processes}个独立进程，每个进程内最多{args.concurrent}个协程同时运行")
    print()
    
    if args.agent == "generator":
        subject_path, missing_problems = get_generator_missing_problems(args.subject_dir)
    elif args.agent == "solver":
        with open(args.model, "r", encoding="utf-8") as f:
            model_config = json.load(f)
        model = model_config.get("agent").get("solver_model")
        subject_path, missing_problems = get_solver_missing_problems(args.subject_dir, model)
    elif args.agent == "assessor":
        subject_path, missing_problems = get_assessor_missing_problems(args.subject_dir)
    problem_list = generate_bfs_problem_queue(subject_path, missing_problems)
#    shuffle(problem_list)
    print(f"总题目数: {len(problem_list)}")

    if len(problem_list) == 0:
        print("没有待处理的题目")
        return

    # 分割题目到不同进程
    chunks = split_into_chunks(problem_list, args.processes)
    print(f"分割为 {len(chunks)} 个chunks，每个chunk大小: {[len(c) for c in chunks]}")

    # 准备进程参数
    process_args = [
        (chunk, args.agent, args.model, i, args.tool_name, args.tool_version, args.concurrent)
        for i, chunk in enumerate(chunks) if len(chunk) > 0
    ]

    start_time = time.time()
    
    # 使用进程池执行
    with mp.Pool(processes=len(process_args)) as pool:
        results = pool.map(run_chunk_in_process, process_args)
    
    total_elapsed = time.time() - start_time
    
    # 统计结果
    total_success = sum(r["success"] for r in results)
    total_failed = sum(r["failed"] for r in results)
    total_processed = total_success + total_failed
    
    print(f"\n🎉 多进程处理完成！")
    print(f"总耗时: {total_elapsed:.1f}秒")
    print(f"处理题目: {total_processed}/{len(problem_list)}")
    print(f"成功: {total_success}, 失败: {total_failed}")
    print(f"成功率: {total_success/total_processed*100:.1f}%" if total_processed > 0 else "成功率: 0%")
    print(f"平均速度: {total_processed/total_elapsed:.2f} 题目/秒")
    
    # 详细进程统计
    print(f"\n📊 各进程详情:")
    total_efficiency = 0
    total_actual_concurrency = 0
    
    for r in results:
        if "error" not in r:
            speed = (r["success"] + r["failed"]) / r["elapsed"] if r["elapsed"] > 0 else 0
            print(f"Process {r['process_id']}: {r['success']} success, {r['failed']} failed, {speed:.2f} 题目/秒")
            print(f"  └─ 最高活跃: {r.get('max_active', 'N/A')}, 平均API时间: {r.get('avg_api_time', 0):.2f}s, 效率: {r.get('efficiency', 0):.1f}%")
            total_efficiency += r.get('efficiency', 0)
            total_actual_concurrency += r.get('actual_concurrency', 0)
        else:
            print(f"Process {r['process_id']}: ERROR - {r['error']}")
    
    # 全局效率分析
    avg_efficiency = total_efficiency / len([r for r in results if "error" not in r]) if results else 0
    print(f"\n🎯 并发效率分析:")
    print(f"平均进程效率: {avg_efficiency:.1f}%")
    print(f"总实际并发度: {total_actual_concurrency:.1f}")
    print(f"理论并发配置: {args.processes * args.concurrent}")
    
    if avg_efficiency < 50:
        print(f"⚠️  效率偏低，可能原因:")
        print(f"   - Flask代理处理能力不足")
        print(f"   - 远程API响应时间过长")
        print(f"   - 网络延迟问题")
        print(f"💡 建议: 降低每进程并发数，或增加进程数")
    elif avg_efficiency > 80:
        print(f"✅ 并发效率良好，可以考虑进一步增加并发数")
    else:
        print(f"📊 并发效率适中，当前配置较为合理")

if __name__ == "__main__":
    # 设置多进程启动方法（Windows需要）
    mp.set_start_method('spawn', force=True)
    main()
