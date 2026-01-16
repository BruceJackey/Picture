import re
import io
import contextlib
import numpy as np
import json
import subprocess
import tempfile
import os
from dp.agent.client import MCPClient

# compute_score 现在也接收 timeout 参数，以便向下传递
def compute_score(code1, code2, timeout: int = 10):
    score = 0.0
    acc = False
    try:
        # 将 timeout 传递给 get_code_results
        result1 = get_code_results(*extract_code(code1), timeout=timeout)
        result2 = get_code_results(*extract_code(code2), timeout=timeout)
        if compare_list_result(result1, result2):
            score = 1.0
            acc = True
        else:
            score = 0.1
    except Exception as e:
        print(e)
        score = 0.0
    return {
        "score": score,
        "acc": acc,
        "pred": result1
    }

def extract_code(raw_code: str) -> tuple[str, str]:
    pattern = r"```(\w+)\n([\s\S]*?)```"
    match = re.match(pattern, raw_code)
    if not match:
        raise ValueError("Invalid code block format")
    language = match.group(1)
    code = match.group(2).strip()
    return language, code

# 修改函数签名，以接收一个 timeout 参数。
def get_code_results(language: str, code: str, timeout: int = 10):
    if language == "python":
        footer = """
import json
import numpy as np
import sys

class NumpyEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.generic):
            return obj.item()
        return json.JSONEncoder.default(self, obj)

if __name__ == "__main__":
    try:
        if "main" in globals() and callable(globals()["main"]):
            result = main()
            # This print is the one we want to capture
            print(json.dumps(result, cls=NumpyEncoder))
    except Exception as e:
        # If the user's code fails, print the error to stderr
        print(f"Error in executed code: {e}", file=sys.stderr)
        sys.exit(1)
"""
        processed_code = code.replace('\\n', '\n').replace('\\r', '\r')
        cleaned_code = processed_code.rstrip().rstrip('\\').rstrip()
        full_code = cleaned_code + "\n\n" + footer
        
        temp_file_name = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as temp_file:
                temp_file_name = temp_file.name
                temp_file.write(full_code)

            completed_process = subprocess.run(
                ['python', temp_file_name],
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding='utf-8'
            )
            
            if completed_process.returncode != 0:
                raise RuntimeError(
                    f"Error executing Python code.\\n"
                    f"--- STDERR ---\\n{completed_process.stderr}\\n"
                    f"--- STDOUT ---\\n{completed_process.stdout}"
                )
            
            stdout_str = completed_process.stdout.strip()
            if not stdout_str:
                 raise ValueError(
                    "Python code executed successfully but produced no output (stdout)."
                 )

            last_line = stdout_str.splitlines()[-1]
            return json.loads(last_line)

        except subprocess.TimeoutExpired:
            # 更新错误信息，使其动态显示超时时间。
            raise TimeoutError(f"Python code execution timed out (> {timeout} seconds)") # <-- 此处已修改
        except json.JSONDecodeError:
            raise ValueError(
                f"The last line of Python code output was not valid JSON.\\n"
                f"--- LAST LINE ---\\n{last_line}\\n"
                f"--- FULL STDOUT ---\\n{completed_process.stdout}"
            )
        finally:
            if temp_file_name and os.path.exists(temp_file_name):
                os.remove(temp_file_name)

    elif language == "julia":
        julia_stdout = subprocess.run(
            ["julia", "--startup-file=no", "-e", code], 
            capture_output=True, text=True, check=True,
            timeout=timeout
        )
        return json.loads(julia_stdout.stdout.strip())
    else:
        raise ValueError(f"Unsupported language: {language}")

def compare_list_result(list1, list2):
    if list1 is None or list2 is None or len(list1) != len(list2):
        return False
        
    for x, y in zip(list1, list2):
        if isinstance(x, np.ndarray):
            x_val = x.item() if x.size == 1 else None
        else:
            x_val = x
        if isinstance(y, np.ndarray):
            y_val = y.item() if y.size == 1 else None
        else:
            y_val = y
            
        if x_val is None or y_val is None:
            return False

        if isinstance(x_val, float) and isinstance(y_val, float) and np.isnan(x_val) and np.isnan(y_val):
            continue
            
        if isinstance(x_val, (int, float)) and isinstance(y_val, (int, float)):
            if np.abs(x_val - y_val) > 1e-6:
                return False
        elif x_val != y_val:
            return False
            
    return True

async def call_execute_code(code, language, timeout, conda_env=None, sandbox=False, image=None, machine_type="c4_m8_cpu"):
    print(f"Executing {language}...")
    execute_code_mcp_url = os.getenv("EXECUTE_CODE_MCP_URL", "http://127.0.0.1:8000/sse")
    args = {
        "language": language,
        "code": code,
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
                "execute_code", args, async_mode=sandbox,
            )
        result_str = res.structuredContent["result"]
        result = json.loads(result_str)
        return result["success"], result["output"], result["error"], result["execution_time"]
    except Exception as e:
        print(f"Error: {e}")
