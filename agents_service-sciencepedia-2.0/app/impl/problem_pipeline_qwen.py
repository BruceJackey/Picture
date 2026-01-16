import argparse
import json
import glob
import os
import shlex
import sys
import uuid
from multiprocessing import Pool
from pathlib import Path
from urllib.parse import urlparse

from filelock import FileLock
from utils.mcphub import deploy_mcp_server, stop_mcp_server
sys.path.append(os.path.join(os.path.dirname(__file__), "verified"))
from verified.verify import insert_db
from dp.agent.server.storage import HTTPSStorage


def load_config(config_file):
    try:
        with open(config_file, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Failed to load config file {config_file}: {e}")
        return {}


def dump_config(config, config_file):
    with open(config_file, 'w') as f:
        json.dump(config, f, indent=4)


def run_command(command):
    ret = os.system(command)
    return ret


def normalize(name):
    return name.replace(" ", "_").replace("(", "").replace(")", "").replace(".", "_").replace("/", "_")


def pipeline(config):
    problems_path = config["problems_path"]
    coding_problems_path = config["coding_problems_path"]
    valid_problems_path = config["valid_problems_path"]
    tool_name = config["tool_name"]
    normalized_tool_name = normalize(tool_name)
    tool_version = config.get("tool_version", "latest")
    subject = config["subject"]
    doc_url = config.get("doc_url")
    repo_url = config.get("repo_url")
    topics = config.get("topics")
    n_topics = config.get("n_topics", 10)
    n_problems = config.get("n_problems", 10)
    difficulty = config.get("difficulty", "advanced_undergraduate")
    education_level = config.get("education_level", "advanced_undergraduate")
    instruction_type = config.get("instruction_type", "general_python")
    topic_extra_instruction = config.get("topic_extra_instruction")
    planner_extra_instruction = config.get("planner_extra_instruction", "Please cover a diverse topics related to it.")
    generator_extra_instruction = config.get("generator_extra_instruction", "Please ensure the developed problem is unfamiliar to you.")
    solver_extra_instruction = config.get("solver_extra_instruction")
    planner_ratio_threshold = config.get("planner_ratio_threshold", 0.9)
    thumbnail_ratio_threshold = config.get("thumbnail_ratio_threshold", 0.9)
    generator_ratio_threshold = config.get("generator_ratio_threshold", 0.9)
    solver1_ratio_threshold = config.get("solver1_ratio_threshold", 0.9)
    solver2_ratio_threshold = config.get("solver2_ratio_threshold", 0.9)
    solver3_ratio_threshold = config.get("solver3_ratio_threshold", 0.9)
    topic_retries = config.get("topic_retries", 3)
    planner_retries = config.get("planner_retries", 3)
    thumbnail_retries = config.get("thumbnail_retries", 3)
    generator_retries = config.get("generator_retries", 3)
    solver1_retries = config.get("solver1_retries", 3)
    solver2_retries = config.get("solver2_retries", 3)
    solver3_retries = config.get("solver3_retries", 3)
    machine_type = config.get("machine_type", "c4_m8_cpu")
    replicas = config.get("replicas", 1)
    verify_batch_size = config.get("verify_batch_size", 1)
    verify_timeout = config.get("verify_timeout", 120)
    solver_max_retries = config.get("solver_max_retries", 5)
    solver_execute_timeout = config.get("solver_execute_timeout", 120)
    sandbox = config.get("sandbox", False)
    sandbox_image = config.get("sandbox_image")
    sandbox_machine_type = config.get("sandbox_machine_type", "c4_m8_cpu")

    subject_dir = f"{problems_path}/{subject}"
    os.makedirs(subject_dir, exist_ok=True)
    model_config = load_config("model_config.json")
    model_config["data_path"] = problems_path
    model_config["solver"]["max_retries"] = solver_max_retries
    model_config["solver"]["execute_tool"]["timeout"] = solver_execute_timeout
    model_config["solver"]["execute_tool"]["sandbox"] = sandbox
    model_config["solver"]["execute_tool"]["image"] = sandbox_image
    model_config["solver"]["execute_tool"]["machine_type"] = sandbox_machine_type
    if "search_tool" in model_config["solver"] and doc_url:
        model_config["solver"]["search_tool"]["rtd_url"] = doc_url
    if solver_extra_instruction:
        model_config["solver"]["extra_instructions"] = solver_extra_instruction
    else:
        model_config["solver"].pop("extra_instructions", None)
    dump_config(model_config, f"{subject_dir}/model_config.json")
    model_config2 = load_config("model_config2.json")
    model_config2["data_path"] = problems_path
    model_config2["solver"]["max_retries"] = solver_max_retries
    model_config2["solver"]["execute_tool"]["timeout"] = solver_execute_timeout
    model_config2["solver"]["execute_tool"]["sandbox"] = sandbox
    model_config2["solver"]["execute_tool"]["image"] = sandbox_image
    model_config2["solver"]["execute_tool"]["machine_type"] = sandbox_machine_type
    if "search_tool" in model_config2["solver"] and doc_url:
        model_config2["solver"]["search_tool"]["rtd_url"] = doc_url
    if solver_extra_instruction:
        model_config2["solver"]["extra_instructions"] = solver_extra_instruction
    else:
        model_config2["solver"].pop("extra_instructions", None)
    dump_config(model_config2, f"{subject_dir}/model_config2.json")
    model_config3 = load_config("model_config3.json")
    model_config3["data_path"] = problems_path
    model_config3["solver"]["max_retries"] = solver_max_retries
    model_config3["solver"]["execute_tool"]["timeout"] = solver_execute_timeout
    model_config3["solver"]["execute_tool"]["sandbox"] = sandbox
    model_config3["solver"]["execute_tool"]["image"] = sandbox_image
    model_config3["solver"]["execute_tool"]["machine_type"] = sandbox_machine_type
    if "search_tool" in model_config3["solver"] and doc_url:
        model_config3["solver"]["search_tool"]["rtd_url"] = doc_url
    if solver_extra_instruction:
        model_config3["solver"]["extra_instructions"] = solver_extra_instruction
    else:
        model_config3["solver"].pop("extra_instructions", None)
    dump_config(model_config3, f"{subject_dir}/model_config3.json")

    if not os.path.isfile(f"{coding_problems_path}/{subject}/raw/summary.csv"):
        if "execute_mcp_url" in config:
            execute_mcp_url = config["execute_mcp_url"]
        elif "image" in config:
            app_key = os.getenv("TOOL_MCP_APP_KEY")
            normalized_tool_version = normalize(tool_version)
            version_name = f"{normalized_tool_name}-{normalized_tool_version}".lower()
            execute_mcp_url = deploy_mcp_server(app_key, config["image"], version_name, machine_type, replicas)

        os.environ["EXECUTE_CODE_MCP_URL"] = execute_mcp_url
        domain = urlparse(execute_mcp_url).netloc
        os.environ["no_proxy"] = "bohrium.oss-cn-zhangjiakou.aliyuncs.com,tiefblue.dp.tech,127.0.0.1,api.gpugeek.com,openapi.dp.tech,tiefblue-nas-acs-bj.bohrium.com,uctj1408217.bohrium.tech," + domain

        ret = run_command("python -m utils.test_execute_code")
        if ret != 0:
            raise RuntimeError("Failed to execute code")

    for _ in range(solver3_retries):
        n_generator = len(glob.glob(f"{coding_problems_path}/{subject}/raw/*/*/generator_output.json"))
        n_solver3 = 0
        for log_file in glob.glob(f"{coding_problems_path}/{subject}/raw/*/*/log.json"):
            log = load_config(log_file)
            for solver in log.get("solver_agent", []):
                if solver["model"] == model_config3["agent"]["solver_model"]:
                    n_solver3 += 1
        if n_solver3 >= n_generator * solver3_ratio_threshold:
            break
        ret = run_command(f"python -m problem_curator_new.main -a solver -m {subject_dir}/model_config3.json {coding_problems_path}/{subject} -t '{tool_name}' -v {tool_version}")
        if ret != 0:
            raise RuntimeError("Failed to solve problems (solver3)")
    else:
        n_generator = len(glob.glob(f"{coding_problems_path}/{subject}/raw/*/*/generator_output.json"))
        n_solver3 = 0
        for log_file in glob.glob(f"{coding_problems_path}/{subject}/raw/*/*/log.json"):
            log = load_config(log_file)
            for solver in log.get("solver_agent", []):
                if solver["model"] == model_config3["agent"]["solver_model"]:
                    n_solver3 += 1
        if n_solver3 < n_generator * solver3_ratio_threshold:
            raise RuntimeError(f"Only {n_solver3} of {n_generator} succeeded in solver3")

    if os.path.exists(f"{coding_problems_path}/{subject}/raw"):
        if not os.path.exists(f"{coding_problems_path}/{subject}/raw/summary.csv"):
            cmd = f"python verified/verify.py {coding_problems_path}/{subject}/raw -b {verify_batch_size} -t {verify_timeout}"
            if sandbox:
                cmd += f" -s -i {sandbox_image} -c {shlex.quote(sandbox_machine_type)}"
            ret = run_command(cmd)
            if ret != 0:
                raise RuntimeError("Failed to verify problems")

        if os.getenv("VERIFY_INSERT_DB") in ["1", "true"]:
            insert_db(Path(f"{coding_problems_path}/{subject}/raw"), tool_name, sandbox_image or config.get("image"), config.get("tool_unique_key"))

    if os.path.exists(f"{coding_problems_path}/{subject}"):
        ret = run_command(f"python utils/collect_succeeded.py {coding_problems_path}/{subject} {valid_problems_path}/{subject} -s qwen-plus")
        if ret != 0:
            raise RuntimeError("Failed to collect valid problems")

    storage = HTTPSStorage({"type": "bohrium"})
    problems_url = storage.upload(str(uuid.uuid4()), f"{valid_problems_path}/{subject}")
    problems_url = "https://" + problems_url
    return problems_url


def process_config(config_file):
    config = load_config(config_file)
    tool_name = config["tool_name"]
    normalized_tool_name = normalize(tool_name)
    coding_problems_path = config["coding_problems_path"]
    valid_problems_path = config["valid_problems_path"]
    subject = config["subject"]
    try:
        problems_url = pipeline(config)
        result_line = f"{tool_name},{problems_url},"
        if os.path.isfile(f"{valid_problems_path}/{subject}/stat.json"):
            with open(f"{valid_problems_path}/{subject}/stat.json", "r") as f:
                stat = json.load(f)
                result_line += f",{stat['score3']},{stat['score2']},{stat['score1']}"
        if os.path.isfile(f"{coding_problems_path}/{subject}/raw/summary.csv"):
            with open(f"{coding_problems_path}/{subject}/raw/summary.csv", "r") as f:
                result_line += "," + ",".join(f.readlines()[-1].split()[1:])
        result_line += "\n"
        with FileLock(".result.csv.lock"):
            with open("result.csv", "a") as f:
                f.write(result_line)
    except Exception as e:
        with FileLock(".result.csv.lock"):
            with open("result.csv", "a") as f:
                f.write(f"{tool_name},,{e}\n")
        raise e
    finally:
        if "execute_mcp_url" not in config and "image" in config:
            app_key = os.getenv("TOOL_MCP_APP_KEY")
            tool_version = config.get("tool_version", "latest")
            normalized_tool_version = normalize(tool_version)
            version_name = f"{normalized_tool_name}-{normalized_tool_version}".lower()
            stop_mcp_server(app_key, version_name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pipeline")
    parser.add_argument('configs', nargs='+', type=str, help='Input a list of config files')
    parser.add_argument("-p", "--pool_size", type=int, default=1, help="Pool size")
    args = parser.parse_args()
    with Pool(args.pool_size) as pool:
        pool.map(process_config, args.configs)
