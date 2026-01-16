import os
import re
import json
import logging
from pathlib import Path
from datetime import datetime
from functools import partial
from typing import override, AsyncGenerator

from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse
from google.genai import types
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event

from ..llm_config import LLMConfig
from ..utils import clean_string_for_markdown, safe_json_dump, load_config
import re
import json
from pathlib import Path
from datetime import datetime
from functools import partial
from ..configs.instructions_config import get_instruction

logger = logging.getLogger(__name__)

def parse_save_output(callback_context: CallbackContext, llm_response: LlmResponse, config: LLMConfig, format_instruct: str):
    """
    Parse the output of the generator agent and save it to state and file.
    """
    agent_name = callback_context.agent_name
    print(f"[Callback] After model call for agent: {agent_name}")

    # --- Inspection ---
    original_text = ""
    if llm_response.content and llm_response.content.parts:
        # Assuming simple text response for this example
        if llm_response.content.parts[0].text:
            original_text = llm_response.content.parts[0].text
            print(f"[Callback] Original text: {original_text}")
    else:
        return
    
    # --- Extract problem and solution ---
    try:
        problem = re.search(r"<problem>(.*?)</problem>", original_text[original_text.rfind("<problem>"):], re.DOTALL).group(1).strip()
        solution = re.search(r"<solution>(.*?)</solution>", original_text[original_text.rfind("<solution>"):], re.DOTALL).group(1).strip()
        answer = re.search(r"<final_answer>(.*?)</final_answer>", original_text[original_text.rfind("<final_answer>"):], re.DOTALL).group(1).strip()
    except:
        print(f"[Callback] Error parsing output: {original_text}")
        return

    
    # --- Save output ---
    run_id = callback_context.state.get("current_run", "")
    name = callback_context.agent_name.split("_")[-1]
    task_id = callback_context.state.get(f"task:{run_id}:{name}", "")
    problem = clean_string_for_markdown(problem)
    solution = clean_string_for_markdown(solution)
    problem = problem + format_instruct

    thinking_text = ""
    if llm_response.content and len(llm_response.content.parts) > 1:
        # Assuming simple text response for this example
        if llm_response.content.parts[1].text:
            thinking_text = llm_response.content.parts[1].text
            #print(f"[Callback] Thinking text: {thinking_text}") # Thinking内容太长，按需取消注释
            thinking_text = re.search(r"<Thinking Block>(.*?)</Thinking Block>", thinking_text[thinking_text.rfind("<Thinking Block>"):], re.DOTALL)
    if thinking_text:
        thinking_text = thinking_text.group(1)
        callback_context.state[f"task_output:{task_id}"] = {
            "task_id": task_id,
            "think": thinking_text,
            "problem": problem,
            "solution": solution,
            "answer": answer
        }
    else:
        callback_context.state[f"task_output:{task_id}"] = {
            "task_id": task_id,
            "problem": problem,
            "solution": solution,
            "answer": answer
        }
    
    #------------------------------------------------------------------------------
    # generate markdown file for human review at initial test stage
    #------------------------------------------------------------------------------
    # markdown_content = []
    # markdown_content.append(f"## Problem {task_id}")
    # markdown_content.append(problem)
    # markdown_content.append("\n---\n")
    # markdown_content.append(f"## Solution")
    # markdown_content.append(solution)
    # markdown_content.append("\n---\n")
    # markdown_content.append(f"## Answer")
    # markdown_content.append(answer)
    # markdown_content.append("\n---\n")
    # with open(f"{problem_directory}/generator_output.md", "w", encoding='utf-8') as f:
    #     f.write('\n'.join(markdown_content))

    problem_directory = f"{callback_context.state['field_directory']}/{task_id}"
    # the problem_directory must be there as log.json is created in planner agent stage
    # if not os.path.exists(problem_directory):
    #     os.makedirs(problem_directory)

    safe_json_dump(callback_context.state[f"task_output:{task_id}"], f"{problem_directory}/generator_output.json", indent=4, ensure_ascii=False)

    if Path(f"{problem_directory}/log.json").exists():
        with open(f"{problem_directory}/log.json", "r", encoding="utf-8") as f:
            log = json.load(f)
    else:
        log = {}

    # use the 'config' object that was passed in to get model and model_config
    # generator_model_obj = config.generator_model
    print(config)
    model_config = config.generator_model_config

    log_delta = {
        "generator_agent": {
            "model": model_config["model_name"],
            "model_config": model_config,
            "extra_instruction": callback_context.state["generator_extra_instruction"].strip(),
            "timestamp": datetime.now().isoformat()
        }
    }
    if thinking_text:
        log_delta["generator_agent"]["think"] = True

    log = log | log_delta
    safe_json_dump(log, f"{problem_directory}/log.json", indent=4, ensure_ascii=False)

    return


def update_invoke_message(callback_context: CallbackContext, llm_request: LlmRequest):
    """
    Generate the invoke message for the generator agent.
    """
    agent_name = callback_context.agent_name
    print(f"[Callback] Before model call for agent: {agent_name}")
    run_id = callback_context.state.get("current_run", "")
    name = callback_context.agent_name.split("_")[-1]
    task_id = callback_context.state.get(f"task:{run_id}:{name}", "")
    problem_thumbnail = callback_context.state.get("current_tasks", {}).get(task_id, "")
    print(f"[Callback] Problem {task_id}: {problem_thumbnail}")
    
    # the mapping of variables are: subject --> course, field --> topic 
    field = callback_context.state.get("field", "").strip()
    subject = callback_context.state.get("subject", "").strip()
    education_level = callback_context.state.get("education_level")
    difficulty = load_config(callback_context.state.get("field_directory") + f"/{task_id}/log.json").get("difficulty", "").replace("_", " ").strip()
    if not all([subject, field, difficulty]): 
        raise ValueError(f"Empty values found: subject={subject}, field={field}, difficulty={difficulty}")

    user_instruction = f"""## TASK
Your task is to expand a given problem thumbnail into a fully specified question on the topic *{field}* within the curriculum *{subject}* at the **{difficulty}** difficulty level. You must also provide a complete solution, **strictly following** the OUTPUT STRUCTURE in the system instruction.

## PROBLEM THUMBNAIL
This is the problem thumbnail you'll be working on: {problem_thumbnail}

## EDUCATION LEVEL
The problem you generate must be suitable for the **{education_level}** level.

## DIFFICULTY LEVEL SPECIFICATION
- **introductory**: Very basic, direct application of definitions or formulas.
- **intermediate**: Standard course-level problems involving multi-step reasoning or combinations of concepts.
- **advanced**: Complex problems requiring deeper insight, abstraction, or unusual combinations of principles.
- **challenge**: Very difficult problems at Olympiad or research level; may involve innovation or highly nontrivial reasoning.
"""

    extra_instruction = callback_context.state.get("generator_extra_instruction", "")
    if difficulty.startswith("challenge"):
        user_instruction += """
## EXTRA INSTRUCTION
Make sure the generated problem is at the **challenge** difficulty level specified above. It **must** be non-routine and require creative reasoning well beyond standard textbook exercises."""
        if extra_instruction:
            user_instruction += f"Here are some extra instruction: {extra_instruction}"
    else:
        if extra_instruction:
            user_instruction += f"""
## EXTRA INSTRUCTION
Here are some extra instruction: {extra_instruction}"""

    llm_request.contents = [types.Content(role="user", parts=[types.Part(text=user_instruction)])]
    return


class GeneratorAgent(LlmAgent):
    def __init__(self, config, llm_config, name, task_id):
        selected_model = llm_config.generator_model

        instruction_type = config.get("instruction_type") if config.get("instruction_type") else load_config(config.get("model_path")).get("instruction_type")
        if not instruction_type:
            raise ValueError("Missing 'instruction_type' in model_config.json")
        
        generator_instruction = get_instruction(instruction_type).get("generator", "")
        if not generator_instruction:
            raise ValueError(f"No generator instruction found for instruction_type={instruction_type}")

        format_instruction = get_instruction(instruction_type).get("final_answer_format", "")
        if not format_instruction:
            raise ValueError(f"No final answer format instruction found for instruction_type={instruction_type}")
        if format_instruction:
            format_instruct = "\n\nFinal Answer Format Requirements:\n\n" + format_instruction

        parse_save_output_with_config = partial(parse_save_output, config=llm_config, format_instruct=format_instruct)

        super().__init__(
            name=f"generator_agent_{name}",
            instruction=generator_instruction,
            model=selected_model,
            description="A generator agent that generates a problem statement, solution and final answer for a given problem description.",
            before_model_callback=update_invoke_message,
            after_model_callback=parse_save_output_with_config,
            output_key=f"generator:{task_id}",
        )
    
    @override
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        try:
            async for event in super()._run_async_impl(ctx):
                yield event
        except Exception as e:
            run_id = ctx.session.state.get("current_run", "")
            name = self.name.split("_")[-1]
            task_id = ctx.session.state.get(f"task:{run_id}:{name}", "")
            with open(f"{ctx.session.state['field_directory']}/{task_id}/generator_error_log.txt", "a", encoding="utf-8") as f:
                f.write(f"[session {ctx.session.id}, agent {self.name}] {e}\n")
            logger.exception(f"[session {ctx.session.id}, agent {self.name}] Error in generator agent: {e}")
            raise e


def _init_generator_agent(config, llm_config, name, task_id):
    """Initialize the generator agent with the given configuration."""
    generator_agent = GeneratorAgent(config, llm_config, name, task_id)
    return generator_agent
