from __future__ import annotations
import json
import re
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable, Union

from filelock import FileLock
from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.adk.models import LlmResponse
from google.genai import types
from typing import Literal

from dp.agent.adapter.adk import CalculationMCPToolset
from dp.agent.client import MCPClient
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams, SseConnectionParams

from ..llm_config import LLMConfig
from ..utils import clean_string_for_markdown, safe_json_dump, load_config
from ..configs.instructions_config import get_instruction
from .web_search import google_search
from .web_parse import parse_htmlpage
from verified.code_reward import get_code_results, call_execute_code


async def _submit_python_code(
        code: str, expected_behavior: str, timeout: int = 120, mode: Literal["local", "mcp"] = "local", conda_env: Optional[str] = None,
        sandbox: bool = False, image: Optional[str] = None, machine_type: str = "c4_m8_cpu") -> Dict[str, Any]:
    """
    Submit the python code and expected behavior to examining the code.
    Args:
        code: The python code to submit.
        expected_behavior: The expected behavior of the code.
    Returns:
        The result of the python code execution.
    """
    if mode == "local":
        try:
            return {
                "status": "ok",
                "result": get_code_results("python", code, timeout=timeout),
                "expected_behavior": expected_behavior
            }
        except Exception as e:
            return {
                "status": "error",
                "message": str(e),
                "expected_behavior": expected_behavior
            }
    elif mode == "mcp":
        success, result, error, exec_time = await call_execute_code(
            code, "python", timeout=timeout, conda_env=conda_env, sandbox=sandbox, image=image, machine_type=machine_type)
        if success:
            return {
                "status": "ok",
                "output": result,
                "error": error,
                "expected_behavior": expected_behavior
            }
        else:
            return {
                "status": "error",
                "output": result,
                "error": error,
                "expected_behavior": expected_behavior
            }
    else:
        raise ValueError(f"Unsupported mode: {mode}")


def _get_rtd_tool(url: Union[Dict[str, str], str], mcp_server: str) -> Callable:
    """
    Get the RTD tool.
    Args:
        url: The URL(s) of the Sphinx-based documentation website.
            If a dictionary is provided, agent need to pass the url_name explicitly.
        mcp_server: The RTD MCP server URL.
    Returns:
        The function to search documentation from the Sphinx-based documentation website(s).
    """
    if isinstance(url, dict) and len(url) > 1:
        async def search_web_docs(url_name: str, query: str, max_results: int = 3) -> List[Dict[str, Any]]:
            """
            Search documentation from the Sphinx-based documentation website.
            """
            try:
                async with MCPClient(mcp_server) as mcp_client:
                    res = await mcp_client.call_tool(
                        "search_web_docs",
                        {
                            "url": url[url_name],
                            "query": query,
                            "max_results": max_results
                        },
                        async_mode=False,
                    )
            except Exception as e:
                return {"status": "error", "message": str(e)}
            return json.loads(res.structuredContent["results"])
        search_web_docs.__doc__ = f"""
        Search documentation from the Sphinx-based documentation website.
        Args:
            url_name: Name of the documentation site.
                Available url_names: {", ".join(url.keys())}.
            query: Search query - API names, modules, classes, functions.
                Examples:
                    - "dolfinx.io.gmsh.cell_perm_array"
                    - "rdkit.Chem.Descriptors"
            max_results: Maximum number of sections to return (default: 3)

        Returns:
            List of documentation sections with title, content, url, score.
        """
        return search_web_docs
    else:
        if isinstance(url, dict) and len(url) == 1:
            url = list(url.values())[0]
        elif isinstance(url, str):
            pass
        else:
            raise ValueError(f"Unsupported url: {url}")
        async def search_web_docs(query: str, max_results: int = 3) -> List[Dict[str, Any]]:
            """
            Search documentation from the Sphinx-based documentation website.
            """
            try:
                async with MCPClient(mcp_server) as mcp_client:
                    res = await mcp_client.call_tool(
                        "search_web_docs",
                        {
                            "url": url,
                            "query": query,
                            "max_results": max_results
                        },
                        async_mode=False,
                    )
            except Exception as e:
                return {"status": "error", "message": str(e)}
            return res.structuredContent["result"]

        search_web_docs.__doc__ = f"""
        Search documentation from the Sphinx-based documentation website: {url}.
        Args:
            query: Search query - API names, modules, classes, functions.
                Examples:
                    - "dolfinx.io.gmsh.cell_perm_array"
                    - "rdkit.Chem.Descriptors"
            max_results: Maximum number of sections to return (default: 3)

        Returns:
            List of documentation sections with title, content, url, score.
        """
    return search_web_docs


# --- Callbacks ---

def init_agent_state(callback_context: CallbackContext) -> None:
    """
    Initialize the agent state, loading the problem statement.
    """
    state = callback_context.state
    problem_directory = state.get("problem_directory", "")

    try:
        generator_output = load_config(f"{problem_directory}/generator_output.json")
    except Exception:
        generator_output = {}

    problem_stat = generator_output.get("problem", "")
    state["problem_statement"] = problem_stat


def statistic_tool(tool: BaseTool, args: Dict[str, Any], tool_context: ToolContext, tool_response: dict):
    if "search" in tool.name:
        tool_context.state["search_tool_calls"] = tool_context.state.get("search_tool_calls", 0) + 1
    if "parse" in tool.name:
        tool_context.state["parse_tool_calls"] = tool_context.state.get("parse_tool_calls", 0) + 1
    if tool.name == "submit_python_code":
        tool_context.state["submit_tool_calls"] = tool_context.state.get("submit_tool_calls", 0) + 1


def parse_save_output(callback_context: CallbackContext, llm_response: LlmResponse, config: LLMConfig):
    """
    Parse the output (looking for tool calls) and save to state and file.
    """
    callback_context.state["candidates_token_count"] = llm_response.usage_metadata.candidates_token_count + callback_context.state.get("candidates_token_count", 0)
    callback_context.state["prompt_token_count"] = llm_response.usage_metadata.prompt_token_count + callback_context.state.get("prompt_token_count", 0)
    callback_context.state["total_token_count"] = llm_response.usage_metadata.total_token_count + callback_context.state.get("total_token_count", 0)

    # --- Inspection ---
    solution = None
    answer = None
    if llm_response.content and llm_response.content.parts:
        for part in llm_response.content.parts:
            if part.text:
                original_text = part.text
                # --- Extract solution ---
                try:
                    solution = re.search(r"<solution>(.*?)</solution>", original_text[original_text.rfind("<solution>"):], re.DOTALL).group(1).strip()
                    answer = re.search(r"<final_answer>(.*?)</final_answer>", original_text[original_text.rfind("<final_answer>"):], re.DOTALL).group(1).strip()
                    break
                except:
                    pass

    if solution is None and answer is None:
        return

    instruction_coding = callback_context.state.get("answer_type") == "code"
    code = answer if instruction_coding else ""

    # --- Save output ---
    task_id = callback_context.state.get("problem_num")
    solution = clean_string_for_markdown(solution)

    model_config = config.solver_model_config

    problem_directory = callback_context.state['problem_directory']
    model_name = model_config.get("model_name", "unknown")
    with FileLock(Path(problem_directory).parent / ".metadata.json.lock"):
        metafile = Path(problem_directory).parent / "metadata.json"
        if metafile.exists():
            with open(f"{metafile}", "r", encoding="utf-8") as f:
                metadata = json.load(f)
            if "solvers" not in metadata:
                metadata["solvers"] = []
        else:
            metadata = {"solvers": []}

        for solver in metadata["solvers"]:
            if solver["model"] == model_name:
                solver_metadata = solver
                break
        else:
            metadata["solvers"].append({"model": model_name})
            solver_metadata = metadata["solvers"][-1]

        solver_metadata["candidates_token_count"] = callback_context.state.get("candidates_token_count", 0) + solver_metadata.get("candidates_token_count", 0)
        solver_metadata["prompt_token_count"] = callback_context.state.get("prompt_token_count", 0) + solver_metadata.get("prompt_token_count", 0)
        solver_metadata["total_token_count"] = callback_context.state.get("total_token_count", 0) + solver_metadata.get("total_token_count", 0)
        safe_json_dump(metadata, metafile, indent=4, ensure_ascii=False)

    solver_output_state_key = f"solver_output_path:{task_id}"
    cached_path = callback_context.state.get(solver_output_state_key)
    if cached_path:
        solver_output = Path(cached_path)
    else:
        # Reuse helper from agent_rerun or define local
        i = 1
        while True:
            candidate = Path(problem_directory) / f"solver_output-{i}.json"
            if not candidate.exists():
                solver_output = candidate
                break
            i += 1
        callback_context.state[solver_output_state_key] = str(solver_output)

    output_data = {
        "task_id": task_id,
        "solution": solution,
        "answer": answer,
        "code": code,
        "model": model_config.get("model_name", "unknown"),
    }

    callback_context.state[f"task_output:{task_id}:solver"] = output_data

    safe_json_dump(
        output_data,
        solver_output,
        indent=4,
        ensure_ascii=False,
    )

    # --- Log ---
    if Path(f"{problem_directory}/log.json").exists():
        with open(f"{problem_directory}/log.json", "r", encoding="utf-8") as f:
            log = json.load(f)
    else:
        log = {}

    log_delta = {
        "solver_agent": [
            {
                "model": model_config.get("model_name", "unknown"),
                "model_config": model_config,
                # Token usage missing here
                "timestamp": datetime.now().isoformat(),
                "submission": True,
                "session_id": callback_context.session.id,
                "search_tool_calls": callback_context.state.get("search_tool_calls", 0),
                "parse_tool_calls": callback_context.state.get("parse_tool_calls", 0),
                "submit_tool_calls": callback_context.state.get("submit_tool_calls", 0),
            }
        ]
    }

    if "solver_agent" not in log:
        log = log | log_delta
    else:
        log["solver_agent"].append(log_delta["solver_agent"][0])

    safe_json_dump(log, f"{problem_directory}/log.json", indent=4, ensure_ascii=False)

# 轻量闭包工具：web search 与 web parse，直接使用本目录的独立实现

async def tool_web_search(query: str, top_k: int = 5) -> Dict[str, Any]:
    """
    Search the web using Google via searchapi.io.
    
    This feature is particularly useful when you need to find relevant code, documentation, or usage examples.
    
    Args:
        query: The search query string. Be specific and include relevant keywords.
            Examples:
                - "deepmd-kit training configuration"
                - "python async http requests best practices"
                - "machine learning potential energy surface"
        top_k: Maximum number of search results to return (default: 5, max recommended: 10).
            More results provide more information but may take longer to process.
    
    Returns:
        A dictionary containing search results from searchapi.io, typically including:
        - Search results with titles, snippets, URLs, and metadata
        - Relevance scores and details
    """
    return await google_search(query, top_k=top_k)

async def tool_web_parse(url: str, user_prompt: str = "", llm: Optional[str] = None) -> Any:
    """
    Fetch and analyze web page content using LLM.
    
    This tool fetches the content from a given URL and uses an LLM to extract and 
    summarize information relevant to your query. It's particularly useful when you 
    need to understand content from external websites, documentation, or resources 
    that aren't in the local codebase.
    
    Args:
        url: The URL of the web page to fetch and analyze. Must be a valid HTTP/HTTPS URL.
            Examples:
                - "https://docs.deepmodeling.com/deepmd-kit/master/"
                - "https://github.com/deepmodeling/deepmd-kit/blob/master/README.md"
                - "https://example.com/documentation"
        user_prompt: Optional query or question to guide the LLM analysis. 
            If provided, the LLM will focus on extracting information relevant to this query.
            If empty, the LLM will provide a general summary of the page content.
            Examples:
                - "What are the key configuration parameters?"
                - "How do I use this API?"
                - "What are the main features?"
        llm: Optional model name to use for parsing. If None, uses the default model 
            configured via OPENAI_MODEL environment variable.
            Examples:
                - "gpt-5"
                - "gpt-4o"
                - None (uses default)
    
    Returns:
        The parsed content from the web page. The format depends on the LLM response:
        - Usually a string containing the extracted/summarized information
        - May be a dictionary if the LLM returns structured JSON
        - Returns error dict {"content": "failed to...", "urls": [], "score": -1} on failure
    """
    return await parse_htmlpage(url, user_prompt=user_prompt, llm=llm)
    
def _init_solver_agent(config: Dict[str, Any], llm_config: LLMConfig) -> LlmAgent:
    """Initialize the solver agent."""

    # Derive task_id from config (required by the solver callbacks and logging)
    if config.get("problem_num", ""):
        task_id = int(config.get("problem_num"))
    else:
        raise ValueError("[ERROR] problem_num is not specified in the configuration.")

    # Resolve instruction_type and answer_type in the same way as agent_single.py
    instruction_type = config.get("instruction_type") or load_config(
        config.get("model_path")
    ).get("instruction_type")
    if not instruction_type:
        raise ValueError("Missing 'instruction_type' in model_config.json")

    if config.get("answer_type", ""):
        answer_type = config.get("answer_type", "")
    else:
        raise ValueError("[ERROR] answer_type is not specified in the configuration.")

    if config.get("tool_name", ""):
        tool_name = config.get("tool_name", "")
    else:
        raise ValueError("[ERROR] tool_name is not specified in the configuration.")
    
    if config.get("tool_version", ""):
        tool_version = config.get("tool_version", "")
    else:
        raise ValueError("[ERROR] tool_version is not specified in the configuration.")

    if answer_type == "calculation":
        solver_instruction = get_instruction(instruction_type).get(
            "calculation_solver", ""
        )
    elif answer_type == "multiple_choice":
        solver_instruction = get_instruction(instruction_type).get(
            "multiple_choice_solver", ""
        )
    elif answer_type == "code":
        solver_instruction = get_instruction(instruction_type,tool_name,tool_version).get(
            "code_solver", ""
        )
    else:
        raise ValueError(
            f"当前的answer_type是{answer_type}，No solver instruction found for instruction_type={instruction_type}"
        )

    LOCAL_EXECUTOR = {"type": "local"}
    LOCAL_STORAGE = {"type": "local"}

    # Resolve configuration
    model_config_path = config.get("model_path")
    model_cfg = load_config(model_config_path) if model_config_path else {}
    solver_cfg = model_cfg.get("solver", {})
    use_submit_tool = solver_cfg.get("use_submit_tool", True)
    use_web_search = solver_cfg.get("use_web_search", True)
    search_tool_cfg = solver_cfg.get("search_tool", {})
    search_type = search_tool_cfg.get("type", "")
    max_retries = solver_cfg.get("max_retries", 3)
    if search_type == "rtd":
        url = search_tool_cfg.get("rtd_url", "")
        mcp_server = search_tool_cfg.get("rtd_mcp_server", "")
        if not url or not mcp_server:
            raise ValueError(
                "solver.search_tool.rtd_url and solver.search_tool.rtd_mcp_server "
                "are not configured."
                )
        toolset_search = _get_rtd_tool(url, mcp_server)
    elif search_type == "mcp":
        url = search_tool_cfg.get("mcp_url", "")
        if not url:
            raise ValueError("solver.search_tool.mcp_url is not configured.")
        if url.endswith("/mcp"):
            toolset_search = CalculationMCPToolset(
                connection_params=StreamableHTTPConnectionParams(
                    url=url,
                    timeout=60,
                    sse_read_timeout=3600,
                ),
                executor=LOCAL_EXECUTOR,
                storage=LOCAL_STORAGE
            )
        elif url.endswith("/sse"):
            toolset_search = CalculationMCPToolset(
                connection_params=SseConnectionParams(
                    url=url,
                    timeout=60,
                    sse_read_timeout=3600,
                ),
                executor=LOCAL_EXECUTOR,
                storage=LOCAL_STORAGE
            )
        else:
            raise ValueError(f"Unsupported mcp_url: {url}")
    else:
        print("use no search tool")
        toolset_search = None

    execute_tool_cfg = solver_cfg.get("execute_tool", {})
    execute_type = execute_tool_cfg.get("type", "local")
    execute_timeout = execute_tool_cfg.get("timeout", 120)
    execute_sandbox = execute_tool_cfg.get("sandbox", False)
    execute_image = execute_tool_cfg.get("image")
    execute_machine_type = execute_tool_cfg.get("machine_type", "c4_m8_cpu")
    conda_env = execute_tool_cfg.get("conda_env", None)
    extra_instructions = solver_cfg.get("extra_instructions", "")

    # Resolve instruction
    # We use a custom simple instruction as requested
    solution_procedure = ""
    if toolset_search:
        solution_procedure += "- You can use search tools to find relevant code or documentation if needed.\n"
    if use_web_search:
        solution_procedure += "- You can use the 'tool_web_search' tool to search the web (Google) for information. This feature is particularly useful when you need to find relevant code, documentation, or usage examples.\n"
        solution_procedure += "- You can use the 'tool_web_parse' tool to fetch and analyze web page content. Provide a URL and optionally a query/question, and the tool will extract relevant information from the webpage using LLM analysis. This is useful when you need to understand content from external websites or documentation.\n"
    if use_submit_tool:
        solution_procedure += "- You can use the 'submit_python_code' tool to submit your python code, and expected behavior. Before final answer, you MUST submit at least once.\n"
        solution_procedure += "- You can submit for multiple times until you get the expected behavior. After each submission, you will see the execution result. Since you have multiple submission opportunities, it is recommended to print useful information to stdout/stderr to assist with subsequent debugging.\n"
        solution_procedure += f"- After getting the expected behavior, or reaching {max_retries} submissions, output your final result enclosed in the XML-style tags: `<solution>` and `<final_answer>`.\n"

    solution_procedure += f"- If the problem explicitly requires the use of the tool {tool_name} to solve it, then the tool must be used in the code directly as required. Do not attempt to bypass the tool or mock its behavior. If the tool is unavailable or unable to meet the requirements of the problem during use, the problem should be considered invalid.\n"
    instruction = (
        solver_instruction.replace("{solution_procedure}", solution_procedure) + "\n\n"
        "This is the problem you'll be working on:\n{problem_statement}\n\nPlease solve it using the available tools.\n\n"
    )
    instruction += extra_instructions

    function_calling_config = types.FunctionCallingConfig(
        mode=types.FunctionCallingConfigMode.ANY
    )
    tool_config = types.ToolConfig(
        function_calling_config=function_calling_config
    )
    generate_content_config = types.GenerateContentConfig(
        tool_config=tool_config
    )

    async def submit_python_code(code: str, expected_behavior: str) -> Dict[str, Any]:
        """
        Submit the python code and expected behavior to examining the code.
        Args:
            code: The python code to submit.
            expected_behavior: The expected behavior of the code.
        Returns:
            The result of the python code execution.
        """
        return await _submit_python_code(
            code, expected_behavior, timeout=execute_timeout, mode=execute_type, conda_env=conda_env,
            sandbox=execute_sandbox, image=execute_image, machine_type=execute_machine_type)

    tools = []
    if toolset_search:
        tools.append(toolset_search)
    if use_web_search:
        tools.append(tool_web_search)
        tools.append(tool_web_parse)
    if use_submit_tool:
        tools.append(submit_python_code)
    return LlmAgent(
        name="solver_agent",
        instruction=instruction,
        model=llm_config.solver_model,
        tools=tools,
        description="A solver agent that uses tools to solve problems and submit answers.",
        before_agent_callback=init_agent_state,
        after_model_callback=partial(parse_save_output, config=llm_config),
        after_tool_callback=statistic_tool,
        generate_content_config=generate_content_config,
    )
