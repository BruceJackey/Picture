from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse
from google.genai import types
from ..llm_config import LLMConfig
from ..utils import clean_string_for_markdown, safe_json_dump, load_config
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
    agent_name = callback_context.agent_name
    #print(f"[Callback] After model call for agent: {agent_name}")

    # --- Inspection ---
    original_text = ""
    if llm_response.content and llm_response.content.parts:
        # Assuming simple text response for this example
        if llm_response.content.parts[0].text:
            original_text = llm_response.content.parts[0].text
            print(f"[Callback] Original text: {original_text}")
    else:
        return
    
    problem_directory = callback_context.state['problem_directory']
    metafile = Path(problem_directory).parent / "metadata.json"
    if metafile.exists():
        with open(f"{metafile}", "r", encoding="utf-8") as f:
            metadata = json.load(f)
    else:
        metadata = {}
    
    metadata["solver_token_usage"] = {
        "candidates_token_count": llm_response.usage_metadata.candidates_token_count + metadata.get("solver_token_usage", {}).get("candidates_token_count", 0),
        "prompt_token_count": llm_response.usage_metadata.prompt_token_count + metadata.get("solver_token_usage", {}).get("prompt_token_count", 0),
        "total_token_count": llm_response.usage_metadata.total_token_count + metadata.get("solver_token_usage", {}).get("total_token_count", 0),
    }
    safe_json_dump(metadata, metafile, indent=4, ensure_ascii=False)

    # --- Extract solution ---
    try:
        solution = re.search(r"<solution>(.*?)</solution>", original_text[original_text.rfind("<solution>"):], re.DOTALL).group(1).strip()
        answer = re.search(r"<final_answer>(.*?)</final_answer>", original_text[original_text.rfind("<final_answer>"):], re.DOTALL).group(1).strip()
    except:
        print(f"[Callback] Error parsing output: {original_text}")
        return

    # --- Save output ---
    task_id = callback_context.state.get("problem_num")
    solution = clean_string_for_markdown(solution)

    # use the 'config' object that was passed in to get model and model_config
    # solver_model_obj = config.solver_model
    # model = solver_model_obj.model
    model_config = config.solver_model_config

    # the problem_directory must be there before the solver agent is called
    solver_output_path = get_next_available_solver_file(Path(problem_directory))
    
    thinking_text = ""
    if llm_response.content and len(llm_response.content.parts) > 1:
        # Assuming simple text response for this example
        if llm_response.content.parts[1].text:
            thinking_text = llm_response.content.parts[1].text
            #print(f"[Callback] Thinking text: {thinking_text}") # Thinking内容太长，按需取消注释
            thinking_text = re.search(r"<Thinking Block>(.*?)</Thinking Block>", thinking_text[thinking_text.rfind("<Thinking Block>"):], re.DOTALL)
    if thinking_text:
        thinking_text = thinking_text.group(1)
        solver_output = {
            "task_id": task_id,
            "think": thinking_text,
            "solution": solution,
            "answer": answer,
            "model": model_config["model_name"]
        }
    else:
        solver_output = {
            "task_id": task_id,
            "solution": solution,
            "answer": answer,
            "model": model_config["model_name"]
        }

    safe_json_dump(solver_output, solver_output_path, indent=4, ensure_ascii=False)

    if Path(f"{problem_directory}/log.json").exists():
        with open(f"{problem_directory}/log.json", "r", encoding="utf-8") as f:
            log = json.load(f)
    else:
        log = {}

    log_delta = {
        "solver_agent": [
            {
                "model": model_config["model_name"],
                "model_config": model_config,
                "token_usage": {
                    "candidates_token_count": llm_response.usage_metadata.candidates_token_count,
                    "prompt_token_count": llm_response.usage_metadata.prompt_token_count,
                    "total_token_count": llm_response.usage_metadata.total_token_count,
                },
                "timestamp": datetime.now().isoformat()
            }
        ]
    }
    if thinking_text:
        log_delta["solver_agent"][0]["think"] = True
    if "solver_agent" not in log:
        log = log | log_delta
    else:
        log["solver_agent"].append(log_delta["solver_agent"][0])

    safe_json_dump(log, f"{problem_directory}/log.json", indent=4, ensure_ascii=False)
    return


def update_invoke_message(callback_context: CallbackContext, llm_request: LlmRequest):
    """
    Generate the invoke message for the generator agent.
    """
    agent_name = callback_context.agent_name
    print(f"[Callback] Before model call for agent: {agent_name}")
    #run_id = callback_context.state.get("current_run", "")
    #name = callback_context.agent_name.split("_")[-1]
    #task_id = callback_context.state.get(f"task:{run_id}:{name}", "")
    # get the problem description from the state
    #problem_desp = callback_context.state.get("current_tasks", {}).get(task_id, "")
    # get the generated problem statement from the state
    #problem_stat = callback_context.state.get(f"task_output:{task_id}", {}).get("problem", "")
    #print(f"[Callback] Problem {task_id}: {problem_desp}")
    problem_stat = load_config(f"{callback_context.state.get('problem_directory')}/generator_output.json").get("problem")
    llm_request.contents = [types.Content(role="user", parts=[types.Part(text=f"This is the problem you'll be working on:\n {problem_stat}")])]
    return


def _init_solver_agent(config, llm_config):
    """Initialize the solvergenerator agent with the given configuration."""
    selected_model = llm_config.solver_model

    instruction_type = config.get("instruction_type") if config.get("instruction_type") else load_config(config.get("model_path")).get("instruction_type")
    if not instruction_type:
        raise ValueError("Missing 'instruction_type' in model_config.json")

    if config.get("answer_type", ""):
        answer_type = config.get("answer_type", "")
    else:
        raise ValueError("[ERROR] answer_type is not specified in the configuration.")
    
    if answer_type == "calculation":
        solver_instruction = get_instruction(instruction_type).get("calculation_solver", "")
    elif answer_type == "multiple_choice":
        solver_instruction = get_instruction(instruction_type).get("multiple_choice_solver", "")
    elif answer_type == "code":
        solver_instruction = get_instruction(instruction_type).get("code_solver", "")
    else:
        raise ValueError(f"当前的answer_type是{answer_type}，No solver instruction found for instruction_type={instruction_type}")
    
    parse_save_output_with_config = partial(parse_save_output, config=llm_config)

    solver_agent = LlmAgent(
        name=f"solver_agent",
        instruction=solver_instruction,
        model=selected_model,
        description="A solver agent that generates a solution and final answer for a given problem.",
        before_model_callback=update_invoke_message,
        after_model_callback=parse_save_output_with_config
    )
    return solver_agent


def get_next_available_solver_file(directory: Path) -> Path:
    """
    Return the next available solver_output filename in the directory.
    Checks for solver_output.json, solver_output-1.json, solver_output-2.json, etc.
    """
    i = 1
    while True:
        candidate = directory / f"solver_output-{i}.json"
        if not candidate.exists():
            return candidate
        i += 1
