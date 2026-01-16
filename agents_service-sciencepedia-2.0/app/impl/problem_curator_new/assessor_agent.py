import re
import json
from functools import partial
from pathlib import Path

from filelock import FileLock
from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmResponse

from .llm_config import LLMConfig
from .utils import safe_json_dump, load_config


assessor_instruction = """
You are a problem value assessor. Below is a problem from a coding practice course on the tool {tool_name}. Please assess whether this problem is sufficiently valuable for helping users utilize the tool, primarily focusing on whether it involves the use of the tool's functions, including using the tool's libraries or calling its API or command line. Assign a score based on the following criteria:
- Give 3 points if the problem examines the use of the tool's main functions.
- Give 2 points if the problem examines the use of the tool's secondary functions, such as pre- or post-data processing.
- Give 1 point if the problem involves assisting the use of the tool, such as generating input files, configuration files, command-line parameters, or parsing output files for the tool, but does not involve actual use of the tool.
- Give 0 points if the problem does not involve the use of the tool, such as not mentioning the tool, bypassing the tool, or simulating the tool's behavior without directly using it.
You must output only an XML-style block starting with `<score>` and ending with `</score>`. Do not include any text, introduction, or explanation before or after this block. Inside the `<score>` block, include only a number from 0 to 3; any other content will be considered invalid.
This is the problem you'll be working on:\n{problem_statement}
"""


def init_agent_state(callback_context: CallbackContext) -> None:
    """
    Initialize the agent state, loading the problem statement.
    """
    problem_directory = callback_context.state.get("problem_directory", "")
    generator_output = load_config(f"{problem_directory}/generator_output.json")
    problem_stat = generator_output.get("problem", "")
    callback_context.state["problem_statement"] = problem_stat


def extract_score(callback_context: CallbackContext, llm_response: LlmResponse, config: LLMConfig):
    agent_name = callback_context.agent_name
    print(f"[Callback] After model call for agent: {agent_name}")

    original_text = ""
    if llm_response.content and llm_response.content.parts and llm_response.content.parts[0].text:
        original_text = llm_response.content.parts[0].text
        print(f"[Callback] Original text: {original_text}")
    else:
        return

    score = re.search(r"<score>(.*?)</score>", original_text[original_text.rfind("<score>"):], re.DOTALL).group(1)
    score = int(score)
    assert score in range(4)
    problem_directory = callback_context.state.get("problem_directory")

    with FileLock(Path(problem_directory).parent / ".metadata.json.lock"):
        metafile = Path(problem_directory).parent / "metadata.json"
        if metafile.exists():
            with open(f"{metafile}", "r", encoding="utf-8") as f:
                metadata = json.load(f)
            if "assessor" not in metadata:
                metadata["assessor"] = {}
        else:
            metadata = {"assessor": {}}

        assessor = metadata["assessor"]
        assessor["candidates_token_count"] = llm_response.usage_metadata.candidates_token_count + assessor.get("candidates_token_count", 0)
        assessor["prompt_token_count"] = llm_response.usage_metadata.prompt_token_count + assessor.get("prompt_token_count", 0)
        assessor["total_token_count"] = llm_response.usage_metadata.total_token_count + assessor.get("total_token_count", 0)
        safe_json_dump(metadata, metafile, indent=4, ensure_ascii=False)

    if Path(f"{problem_directory}/log.json").exists():
        with open(f"{problem_directory}/log.json", "r", encoding="utf-8") as f:
            log = json.load(f)
    else:
        log = {}

    model_config = config.assessor_model_config
    log["assessor"] = {
        "model": model_config.get("model_name", "unknown"),
        "model_config": model_config,
        "score": score,
    }
    safe_json_dump(log, f"{problem_directory}/log.json", indent=4, ensure_ascii=False)


def _init_assessor_agent(config, llm_config):
    selected_model = llm_config.assessor_model

    tool_name = config.get("tool_name", "")
    if not tool_name:
        raise ValueError("[ERROR] tool_name is not specified in the configuration.")

    assessor_agent = LlmAgent(
        name="assessor_agent",
        instruction=assessor_instruction.replace("{tool_name}", tool_name),
        model=selected_model,
        description="A planner agent that generates a list of problems for a team of specialized agents to solve.",
        before_agent_callback=init_agent_state,
        after_model_callback=partial(extract_score, config=llm_config),
    )

    return assessor_agent
