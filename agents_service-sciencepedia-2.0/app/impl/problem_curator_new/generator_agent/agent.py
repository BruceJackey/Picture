import os
import re
import json
import logging
from pathlib import Path
from datetime import datetime
from functools import partial
from typing import Any, Dict

from filelock import FileLock
from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event

from ..llm_config import LLMConfig
from ..utils import clean_string_for_markdown, safe_json_dump, load_config
from ..solver_agent.agent import tool_web_search, tool_web_parse
import re
import json
from pathlib import Path
from datetime import datetime
from functools import partial
from ..configs.instructions_config import get_instruction

def parse_save_output(callback_context: CallbackContext, llm_response: LlmResponse, config: LLMConfig):
    """
    Parse the output of the generator agent and save it to state and file.
    """
    #agent_name = callback_context.agent_name
    #print(f"[Callback] After model call for agent: {agent_name}")

    callback_context.state["candidates_token_count"] = llm_response.usage_metadata.candidates_token_count + callback_context.state.get("candidates_token_count", 0)
    callback_context.state["prompt_token_count"] = llm_response.usage_metadata.prompt_token_count + callback_context.state.get("prompt_token_count", 0)
    callback_context.state["total_token_count"] = llm_response.usage_metadata.total_token_count + callback_context.state.get("total_token_count", 0)

    # --- Inspection ---
    original_text = ""
    if llm_response.content and llm_response.content.parts and llm_response.content.parts[0].text:
        original_text = llm_response.content.parts[0].text
        #print(f"[Callback] Original text: {original_text}")
    else:
        return

    # --- Extract problem and solution ---
    try:
        try:
            answer = re.search(r"<final_answer>(.*?)</final_answer>", original_text[original_text.rfind("<final_answer>"):], re.DOTALL).group(1).strip()
        except:
            answer = re.search(r"<final_answer>(.*)", original_text[original_text.rfind("<final_answer>"):], re.DOTALL).group(1).strip()
        if answer == "thumbnail invalid":
            return
        problem = re.search(r"<problem>(.*?)</problem>", original_text[original_text.rfind("<problem>"):], re.DOTALL).group(1).strip()
        solution = re.search(r"<solution>(.*?)</solution>", original_text[original_text.rfind("<solution>"):], re.DOTALL).group(1).strip()
    except:
        print(f"[Callback] Error parsing output: {original_text}")
        return
    
    problem_directory = callback_context.state["problem_directory"]
    with FileLock(Path(problem_directory).parent / ".metadata.json.lock"):
        metafile = Path(problem_directory).parent / "metadata.json"
        if metafile.exists():
            with open(f"{metafile}", "r", encoding="utf-8") as f:
                metadata = json.load(f)
        else:
            metadata = {}

        metadata["generator_token_usage"] = {
            "candidates_token_count": callback_context.state.get("candidates_token_count", 0) + metadata.get("generator_token_usage", {}).get("candidates_token_count", 0),
            "prompt_token_count": callback_context.state.get("prompt_token_count", 0) + metadata.get("generator_token_usage", {}).get("prompt_token_count", 0),
            "total_token_count": callback_context.state.get("total_token_count", 0) + metadata.get("generator_token_usage", {}).get("total_token_count", 0),
        }
        safe_json_dump(metadata, metafile, indent=4, ensure_ascii=False)

    # --- Save output ---
    task_id = callback_context.state.get("problem_num")
    problem = clean_string_for_markdown(problem)
    solution = clean_string_for_markdown(solution)
    problem = problem#+ format_instruct

    model_config = config.generator_model_config

    thinking_text = ""
    if llm_response.content and len(llm_response.content.parts) > 1:
        # Assuming simple text response for this example
        if llm_response.content.parts[1].text:
            thinking_text = llm_response.content.parts[1].text
            #print(f"[Callback] Thinking text: {thinking_text}") # Thinking内容太长，按需取消注释
            thinking_text = re.search(r"<Thinking Block>(.*?)</Thinking Block>", thinking_text[thinking_text.rfind("<Thinking Block>"):], re.DOTALL)
    if thinking_text:
        thinking_text = thinking_text.group(1)
        generator_output = {
            "task_id": task_id,
            "think": thinking_text,
            "problem": problem,
#            **({"extra_format_instruction": extra_format_instruct} if extra_format_instruct else {}),
            "solution": solution,
            "answer": answer
        }
    else:
        generator_output = {
            "task_id": task_id,
            "problem": problem,
#            **({"extra_format_instruction": extra_format_instruct} if extra_format_instruct else {}),
            "solution": solution,
            "answer": answer
        }

    # the problem_directory must be there as log.json is created in planner agent stage
    # if not os.path.exists(problem_directory):
    #     os.makedirs(problem_directory)

    if Path(f"{problem_directory}/log.json").exists():
        with open(f"{problem_directory}/log.json", "r", encoding="utf-8") as f:
            log = json.load(f)
    else:
        log = {}

    log_delta = {
        "generator_agent": {
            "model": model_config["model_name"],
            "model_config": model_config,
            "extra_instruction": callback_context.state["generator_extra_instruction"].strip(),
            "timestamp": datetime.now().isoformat(),
            "session_id": callback_context.session.id,
            "search_tool_calls": callback_context.state.get("search_tool_calls", 0),
            "parse_tool_calls": callback_context.state.get("parse_tool_calls", 0),
        }
    }
    if thinking_text:
        log_delta["generator_agent"]["think"] = True


    log = log | log_delta
    safe_json_dump(log, f"{problem_directory}/log.json", indent=4, ensure_ascii=False)

    safe_json_dump(generator_output, f"{problem_directory}/generator_output.json", indent=4, ensure_ascii=False)

    # use the 'config' object that was passed in to get model and model_config
    # generator_model_obj = config.generator_model
    return


def statistic_tool(tool: BaseTool, args: Dict[str, Any], tool_context: ToolContext, tool_response: dict):
    if "search" in tool.name:
        tool_context.state["search_tool_calls"] = tool_context.state.get("search_tool_calls", 0) + 1
    if "parse" in tool.name:
        tool_context.state["parse_tool_calls"] = tool_context.state.get("parse_tool_calls", 0) + 1


def update_invoke_message(callback_context: CallbackContext, llm_request: LlmRequest):
    """
    Generate the invoke message for the generator agent.
    """
    agent_name = callback_context.agent_name
    print(f"[Callback] Before model call for agent: {agent_name}")
    problem_directory = callback_context.state.get("problem_directory", "")
    with open(f"{problem_directory}/log.json", "r", encoding="utf-8") as f:
        log = json.load(f)
    problem_thumbnail = log.get("thumbnail", "").strip()

    # the mapping of variables are: subject --> course, field --> topic
    field = callback_context.state.get("field", "").strip()
    subject = callback_context.state.get("subject", "").strip()
    education_level = callback_context.state.get("education_level")
    answer_type = log.get("answer_type", "").replace("_", " ").strip()
    if not all([subject, field, answer_type]):
        raise ValueError(f"Empty values found: subject={subject}, field={field}, answer_type={answer_type}")

    user_instruction = f"""## TASK
Your task is to expand a given problem thumbnail into a fully specified question on the topic *{field}* within the curriculum *{subject}*, The final answer of question must be {answer_type}. You must also provide a complete solution, **strictly following** the OUTPUT STRUCTURE in the system instruction.

## PROBLEM THUMBNAIL
This is the problem thumbnail you'll be working on: {problem_thumbnail}

## EDUCATION LEVEL
The problem you generate must be suitable for the **{education_level}** level.
"""

    extra_instruction = callback_context.state.get("generator_extra_instruction", "")
    if extra_instruction:
        user_instruction += f"Here are some extra instruction: {extra_instruction}"

    llm_request.contents = [types.Content(role="user", parts=[types.Part(text=user_instruction)])]
    return

def _init_generator_agent(config, llm_config):
    """Initialize the generator agent with the given configuration."""
    selected_model = llm_config.generator_model

    instruction_type = config.get("instruction_type") if config.get("instruction_type") else load_config(config.get("model_path")).get("instruction_type")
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
        generator_instruction = get_instruction(instruction_type).get("calculation_generator", "")
    elif answer_type == "multiple_choice":
        generator_instruction = get_instruction(instruction_type).get("multiple_choice_generator", "")
    elif answer_type == "code":
        generator_instruction = get_instruction(instruction_type,tool_name,tool_version).get("code_generator", "")
    else:
        raise ValueError(f"当前的answer_type是{answer_type}，No generator instruction found for instruction_type={instruction_type}")

#    format_instruction = get_instruction(instruction_type).get("final_answer_format", "")
#    extra_final_answer_format_instruction = get_instruction(instruction_type).get("extra_final_answer_format_instruction", "")
#    if not format_instruction:
#        raise ValueError(f"No final answer format instruction found for instruction_type={instruction_type}")
#    if format_instruction:
#        format_instruct = "\n\nFinal Answer Format Requirements:\n\n" + format_instruction + extra_final_answer_format_instruction

    parse_save_output_with_config = partial(parse_save_output, config=llm_config)#, format_instruct=format_instruct, extra_format_instruct=extra_final_answer_format_instruction)

    tools = [tool_web_search,tool_web_parse]

    generator_agent = LlmAgent(
        name=f"generator_agent",
        instruction=generator_instruction,
        model=selected_model,
        tools=tools,
        description="A generator agent that uses tools to generate a problem statement, solution and final answer for a given problem description.",
        before_model_callback=update_invoke_message,
        after_model_callback=parse_save_output_with_config,
        after_tool_callback=statistic_tool,
    )
    return generator_agent
