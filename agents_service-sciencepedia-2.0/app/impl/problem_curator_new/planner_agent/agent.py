import re
from functools import partial

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse

from ..llm_config import LLMConfig
from ..utils import load_config, normalized_name
from ..configs.instructions_config import get_instruction

def update_topic_invoke_message(callback_context: CallbackContext, llm_request: LlmRequest):
    """定义topic planner agent的user prompt"""
    agent_name = callback_context.agent_name
    print(f"[Callback] Before model call for agent: {agent_name}")

    subject = callback_context.state.get("subject", "").strip()
    field = callback_context.state.get("field", "").strip()
    education_level = callback_context.state.get("education_level", "").strip()

    user_instruction = f"""
Your task is to generate a list of ideas related to the topic **{field}** in the context of the course **{subject}** at the **{education_level}** level. Please **strictly following** the OUTPUT STRUCTURE in the system instruction.
"""
    llm_request.contents = [types.Content(role="user", parts=[types.Part(text=user_instruction)])]
    return

def extract_ideas_and_update_thumbnail_message(callback_context: CallbackContext, llm_response: LlmResponse):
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
    
    ideas = re.search(r"<ideas>(.*?)</ideas>", original_text[original_text.rfind("<ideas>"):], re.DOTALL).group(1).strip()
    user_instruction = f"""
Your task is to analyze the essence of each raw idea provided below. For each idea, assign it a specific answer format tag **strictly following** the OUTPUT STRUCTURE in the system instruction.

Here are the raw ideas:
{ideas}
"""
    return LlmResponse(content=types.Content(role="user", parts=[types.Part(text=user_instruction)]))

def extract_tasks(callback_context: CallbackContext, llm_response: LlmResponse, config: LLMConfig):

    """
    Generate tasks from the planner agent's response, save it to state and file.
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
    # --- Extract tasks ---
    generated_problems = re.search(r"<problems>(.*?)</problems>", original_text[original_text.rfind("<problems>"):], re.DOTALL).group(1)

    problems = [
        problem[1:].strip()
        for problem in generated_problems.split("\n")
        if problem.strip() and 10 <= len(problem.strip()) <= 500
    ]
    failed_problems = [
        problem[1:].strip()
        for problem in generated_problems.split("\n")
        if problem.strip() and (len(problem.strip()) < 10 or len(problem.strip()) > 500)
    ]

    callback_context.state["total_tasks"] = len(problems)
    callback_context.state["current_tasks"] = {task_id: problem for task_id, problem in enumerate(problems)}
    callback_context.state["all_tasks"] = callback_context.state["current_tasks"]

    field_directory = callback_context.state['field_directory']

    question_list_file = Path(field_directory) / "question_list.json"
    if question_list_file.exists():
        with open(f"{question_list_file}", "r", encoding="utf-8") as f:
            question_list = json.load(f)
        offset_number = len(question_list)
    else:
        question_list = {}
        offset_number = 0

    question_list = question_list | {offset_number + task_id: problem for task_id, problem in enumerate(problems)}
    safe_json_dump(question_list, question_list_file, indent=4, ensure_ascii=False)

    thinking_text = ""
    if llm_response.content and len(llm_response.content.parts) > 1:
        # Assuming simple text response for this example
        if llm_response.content.parts[1].text:
            thinking_text = llm_response.content.parts[1].text
            #print(f"[Callback] Thinking text: {thinking_text}") # Thinking内容太长，按需取消注释
            thinking_text = re.search(r"<Thinking Block>(.*?)</Thinking Block>", thinking_text[thinking_text.rfind("<Thinking Block>"):], re.DOTALL)
    if thinking_text:
        thinking_text = thinking_text.group(1)
        think_file = Path(field_directory) / "planner_think.json"
        if think_file.exists():
            with open(f"{think_file}", "r", encoding="utf-8") as f:
                think_list = json.load(f)
        else:
            think_list = []
        think_list.append({"think": thinking_text})
        safe_json_dump(think_list, think_file, indent=4, ensure_ascii=False)
    
 
    metafile = Path(field_directory) / "metadata.json"
    if metafile.exists():
        with open(f"{metafile}", "r", encoding="utf-8") as f:
            metadata = json.load(f)
        count = metadata["count"]
        bad_thumbnails = getattr(metadata, "bad_thumbnails", [])
    else:
        count, bad_thumbnails = 0, []

    metadata = {
        "job_id": callback_context.invocation_id,
        "count": count + int(callback_context.state['count']),
        "field": callback_context.state['field'],
        "bad_thumbnails": bad_thumbnails.extend(failed_problems),
    }
    safe_json_dump(metadata, metafile, indent=4, ensure_ascii=False)


    # use the 'config' object that was passed in to get model and model_config
    planner_model_obj = config.planner_model
    print("Inspecting planner_model_obj:", vars(planner_model_obj))
    model_config = config.planner_model_config

    for n in range(len(problems)):
        problem_dir = Path(field_directory) / str(n+offset_number)
        if not problem_dir.exists():
            try:
                problem_dir.mkdir()

                log = {
                    "field": callback_context.state["field"],
#                    "difficulty": callback_context.state["difficulty"],
                    "thumbnail": problems[n],
                    "answer_type": get_answer_type(problems[n]),
                    "planner_agent": {
                        "model": model_config["model_name"],
                        "model_config": model_config,
                        "extra_instruction": callback_context.state["planner_extra_instruction"].strip(),
                        "timestamp": datetime.now().isoformat()
                    }
                }

                safe_json_dump(log, problem_dir / "log.json", indent=4, ensure_ascii=False)

            except Exception as e:
                sys.exit(f"Failed to create problem directory: {e}")
    return

def _init_topic_agent(config, llm_config):
    selected_model = llm_config.planner_model

    instruction_type = config.get("instruction_type") if config.get("instruction_type") else load_config(config.get("model_path")).get("instruction_type")
    if not instruction_type:
        raise ValueError("Missing 'instruction_type' in model_config.json")

    topic_instruction = get_instruction(instruction_type).get("topic_planner", "")
    if not topic_instruction:
        raise ValueError(f"No planner instruction found for instruction_type={instruction_type}")
    
    topic_agent = LlmAgent(
        name="topic_planner_agent",
        instruction=topic_instruction,
        model=selected_model,
        description="A planner agent that generates a list of problems for a team of specialized agents to solve.",
        before_model_callback=update_topic_invoke_message,
        after_model_callback=extract_ideas_and_update_thumbnail_message,
#        output_key="problems_plan",
    )

    return topic_agent


def _init_thumbnail_agent(config, llm_config):
    selected_model = llm_config.planner_model

    instruction_type = config.get("instruction_type") if config.get("instruction_type") else load_config(config.get("model_path")).get("instruction_type")
    if not instruction_type:
        raise ValueError("Missing 'instruction_type' in model_config.json")

    thumbnail_instruction = get_instruction(instruction_type).get("thumbnail_planner", "")
    if not thumbnail_instruction:
        raise ValueError(f"No planner instruction found for instruction_type={instruction_type}")
    
    thumbnail_agent = LlmAgent(
        name="thumbnail_planner_agent",
        instruction=thumbnail_instruction,
        model=selected_model,
        description="A planner agent that generates a list of problems for a team of specialized agents to solve.",
        after_model_callback=extract_tasks,
        output_key="thumbnails_plan",
    )

    return thumbnail_agent

def get_answer_type(thumbnail: str) -> str:
    pattern = r"^\[([^\]]+)\]" #r"^\[([^|]+)\|\s*([^\]]+)\]"
    m = re.match(pattern, thumbnail.strip())
    if m:
        #answer_type = m.group(2).strip()
        answer_type = m.group(1).strip()
        return answer_type