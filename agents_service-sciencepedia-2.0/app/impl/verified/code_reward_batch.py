import os
import re
import numpy as np
from collections import defaultdict
import json
import asyncio
from dp.agent.client import MCPClient

async def exec_language(code_list, language, conda_env=None, timeout=120, sandbox=False, image=None, machine_type="c4_m8_cpu"):
    print(f"Executing {language}...")
    print(f"Num of codes {len(code_list)}")
    execute_code_mcp_url = os.getenv("EXECUTE_CODE_MCP_URL", "http://127.0.0.1:8000/sse")
    # code_list = ["import numpy\nimport scipy\n"+c for c in code_list]
    args = {
        "language": language,
        "code_list": code_list,
        "timeout": timeout,
        "conda_env": conda_env,
    }
    if sandbox:
        args["executor"] = {
            "type": "dispatcher",
            "machine": {
                "batch_type": "OpenAPI",
                "context_type": "OpenAPI",
                "remote_profile": {
                    "access_key": os.getenv("BOHRIUM_ACCESS_KEY"),
                    "project_id": int(os.getenv("BOHRIUM_PROJECT_ID")),
                    "image_address": image,
                    "platform": "ali",
                    "machine_type": machine_type,
                },
            },
        }
    try:
        async with MCPClient(execute_code_mcp_url) as mcp_client:
            res = await mcp_client.call_tool(
                "execute_codes_parallel", args, async_mode=sandbox,
            )
        result_str = res.structuredContent["result"]
        results = json.loads(result_str)
        if isinstance(results, list):
            success = [r['success'] for r in results]
            output = [r['output'] for r in results]
            error = [r['error'] for r in results]
            exec_time = [r['execution_time'] for r in results]
        else:
            success = [False] * len(code_list)
            output = [""] * len(code_list)
            error = [results["error"]] * len(code_list)
            exec_time = [0.0] * len(code_list)
        # return [r['output'] if r['success'] else r['error'] for r in results]
        return success, output, error, exec_time
    except Exception as e:
        print(f"Error: {e}")

def reward_batch_code_crosscheck(data_source:str,
    solution_str_list, ground_truth_list, extra_info=None,
):
    num_solutions = len(solution_str_list)
    result_list = [None] * num_solutions
    acc_list = [False] * num_solutions
    code_batches = defaultdict(list)
    for idx in range(num_solutions):
        sol_str, truth_str = solution_str_list[idx], ground_truth_list[idx]
        
        lang1, code1 = extract_code(sol_str)
        lang2, code2 = extract_code(truth_str)

        # The check fails if code can't be extracted from either, or if languages mismatch.
        if lang1 is None or lang2 is None or lang1 != lang2:
            continue # The result for this index remains False/None

        # If valid and languages match, add to the batch for later execution.
        code_batches[lang1].append((idx, code1, code2))
    for language, jobs in code_batches.items():
        if not jobs:
            continue
        original_indices = [job[0] for job in jobs]
        batch_sol_code = [job[1] for job in jobs]
        batch_truth_code = [job[2] for job in jobs]
        code_list = batch_sol_code + batch_truth_code
        results = asyncio.run(exec_language(code_list, language))

        num_jobs = len(jobs)
        sol_results = results[:num_jobs]
        truth_results = results[num_jobs:]

        for i in range(num_jobs):
            original_idx = original_indices[i]
            sol_res = sol_results[i]
            truth_res = truth_results[i]

            print(f"{sol_res} vs {truth_res}")
            if sol_res == truth_res:
                print(f"correct")
                acc_list[original_idx] = True
                result_list[original_idx] = sol_res
    return acc_list, result_list

def extract_boxed_content(s: str) -> str:
    """
    Extract the content inside the first \boxed{} LaTeX command, handling nested braces.
    
    Args:
        s (str): Input string containing the boxed expression
        
    Returns:
        str: The content inside the boxed braces, or empty string if not found
    """
    # Find the start of the \boxed{ command
    start = s.find(r'\boxed{')
    if start == -1:
        return ""
    
    # Position after the opening '{' of \boxed
    content_start = start + len(r'\boxed{')
    balance = 1  # Start with 1 because we've already encountered the opening '{'
    end_pos = None
    
    # Iterate to find the matching closing '}'
    for i in range(content_start, len(s)):
        char = s[i]
        if char == '{':
            balance += 1
        elif char == '}':
            balance -= 1
        if balance == 0:
            end_pos = i
            break
    
    if end_pos is None:
        return ""  # No closing brace found
    
    return s[content_start:end_pos]

def remove_boxed(text):
    if "\\boxed{" in text:
        return extract_boxed_content(text)
    else:
        return text


def last_boxed_only_string(string):
    idx = string.rfind("\\boxed")
    if "\\boxed " in string:
        return "\\boxed " + string.split("\\boxed ")[-1].split("$")[0]
    if idx < 0:
        idx = string.rfind("\\fbox")
        if idx < 0:
            return None

    i = idx
    right_brace_idx = None
    num_left_braces_open = 0
    while i < len(string):
        if string[i] == "{":
            num_left_braces_open += 1
        if string[i] == "}":
            num_left_braces_open -= 1
            if num_left_braces_open == 0:
                right_brace_idx = i
                break
        i += 1

    if right_brace_idx is None:
        retval = None
    else:
        retval = string[idx : right_brace_idx + 1]

    return retval

def extract_code(raw_code: str) -> tuple[str, str]:
    if not raw_code:
        return None, None
    pattern = r"```(\w+)\n([\s\S]*?)```"
    match = re.match(pattern, raw_code)
    if not match:
        return None, None
    language = match.group(1)
    code = match.group(2).strip()
    return language, code




if __name__ == "__main__":
    answer_0 = r"\boxed{a^\dagger a}"
    

    # data_source = "theoritical_physics"
    # reward_metric = compute_score(data_source, answer_2, answer_3)
    # print(reward_metric["acc"])
