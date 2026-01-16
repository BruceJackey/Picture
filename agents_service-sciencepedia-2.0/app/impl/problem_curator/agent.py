import os
import json
import secrets
from pathlib import Path
from typing import ClassVar, List, Callable

from google.adk.events import Event, EventActions
from google.adk.agents import BaseAgent, ParallelAgent, SequentialAgent, LoopAgent
from google.genai import types
from google.adk.agents.callback_context import CallbackContext

from pydantic import PrivateAttr

from .planner_agent.new_agent import _init_topic_agent, _init_thumbnail_agent
from .generator_agent.agent import _init_generator_agent
from .solver_agent.agent import _init_solver_agent
from .planner_agent.agent import _init_planner_agent
from .utils import load_config, normalized_name

def set_session_state(config: dict = {}):
    """
    Returns a callback function with the specified config path.
    """
    def callback(callback_context: CallbackContext):
        """
        Set session state with default values loaded from configuration file.
        """
        model_config = load_config(config["model_path"])

        if config.get("subject", ""):
            subject = config.get("subject", "")
#            if normalized_name(subject) not in model_config.get("subject_list", []):
#                raise ValueError(f"[ERROR] Invalid subject : {subject}")
        else:
            raise ValueError("[ERROR] Subject is not specified in the configuration.")
        if callback_context.state.get("subject") != subject:
            callback_context.state['subject'] = subject.removesuffix("_undergraduate").replace("_", " ")
        print(f"-----------------------------------------------------------------")
        print(f"subject: {callback_context.state['subject']}")
        print(f"-----------------------------------------------------------------")

        if callback_context.state.get("k") is None:
            # Future improvement: set k for every topic in problem_config (now read from model_config)
            callback_context.state['k'] = config.get("k", 1)

        if config.get("count", ""):
            count = config.get("count", "")
        else:
            raise ValueError("[ERROR] count is not specified in the configuration.")
        if callback_context.state.get("count") != count:
            callback_context.state['count'] = config.get("count", 20)
    
        if config.get("difficulty", ""):
            difficulty = config.get("difficulty", "")
        else:
            raise ValueError("[ERROR] difficulty is not specified in the configuration.")
        if callback_context.state.get("difficulty") != difficulty:
            callback_context.state['difficulty'] = config.get("difficulty")

        if config.get("instruction_type", ""):
            instruction_type = config.get("instruction_type", "")
        else:
            raise ValueError("[ERROR] instruction_type is not specified in the configuration.")
        if callback_context.state.get("instruction_type") != instruction_type:
            callback_context.state['instruction_type'] = instruction_type

        if callback_context.state.get("education_level") != config.get("education_level"):
            callback_context.state["education_level"] = config.get("education_level")

        if callback_context.state.get("planner_extra_instruction") != config.get("planner_extra_instruction"):
            callback_context.state['planner_extra_instruction'] = config.get("planner_extra_instruction", "")

        if callback_context.state.get("generator_extra_instruction") != config.get("generator_extra_instruction"):
            callback_context.state['generator_extra_instruction'] = config.get("generator_extra_instruction", "")

        if callback_context.state.get("field") != config.get("field"):
            # update field & field_directory when field is changed in the same session
            callback_context.state['field'] = config.get("field", "")
            field = normalized_name(callback_context.state['field'])
            subject = normalized_name(subject)

            data_path = model_config.get("data_path")
            if config.get("agent_type") == "problem_solver":
                field_directory = f"{data_path}/{subject}/problem_solving/{field}"
            else:
                field_directory = f"{data_path}/{subject}/raw/{field}"
            callback_context.state['field_directory'] = field_directory
            if not os.path.exists(field_directory):
                os.makedirs(field_directory)

        print(callback_context.state.to_dict())
        return
        
    return callback
    
def update_result(callback_context: CallbackContext):
    run_id = callback_context.state.get("current_run", "")
    name = callback_context.agent_name.split("_")[-1]
    task_id = callback_context.state.get(f"task:{run_id}:{name}", "")
    callback_context.state[f"result:{run_id}:{name}"] = task_id
    return

def init_generator_agent(config, llm_config, name, task_id):
    generator_agent = _init_generator_agent(config, llm_config, name, task_id)
    
    worker_agent = SequentialAgent(
        name=f"worker_agent_{name}",
        description="Execute the problem generation and solving process",
        sub_agents=[generator_agent],
        after_agent_callback=update_result,
    )
    return worker_agent


def set_generator_session_state(config: dict = {}):
    read_planner_result = set_session_state(config)
    def extract_problems(callback_context: CallbackContext):
        """
        Generate tasks from the planner agent's response, save it to state and file.
        """
        read_planner_result(callback_context)
        agent_name = callback_context.agent_name
        
        print(f"[Callback] After model call for agent: {agent_name}")
        question_list_file = Path(callback_context.state['field_directory']) / "question_list.json"
       
        if question_list_file.exists():
            with open(f"{question_list_file}", "r") as f:
                all_problems = json.load(f)
        else:
            error_msg = f"[CRITICAL ERROR] Question list file not found: {question_list_file}"
            print(error_msg)
            print(f"[ERROR] Field directory: {callback_context.state.get('field_directory', 'unknown')}")
            print(f"[ERROR] Cannot continue without existing question list file.")
            raise FileNotFoundError(error_msg)
        
        callback_context.state['num_total_problems'] = len(all_problems)

        missing_outputs = []
        base_path = Path(callback_context.state['field_directory'])
        filter_data = load_config(config["model_path"]).get("filter", {}).get("generator", {})
        for i in range(callback_context.state['num_total_problems']):  # 0 to N inclusive
            dir_path = base_path / str(i)
            json_file = dir_path / "generator_output.json"
            log_file = dir_path / "log.json"
        
            # Check if directory exists and if generator_output.json exists
            if not dir_path.exists() or not json_file.exists():
                # skip task if error log exists
                if os.path.exists(dir_path / "generator_error_log.txt"):
                    continue
                if not filter_data:
                    missing_outputs.append(i)
                else:
                    log_data = load_config(log_file)
                    # Check if the output meets the filter criteria
                    if all(
                        (log_data.get(key) in value if isinstance(value, list) else log_data.get(key) == value)
                        for key, value in filter_data.items()
                    ):
                        missing_outputs.append(i)
        k = callback_context.state.get("k", 1)
        if len(missing_outputs) == 0:
            callback_context.state["work_state"] = "completed"
        callback_context.state['missing_outputs'] = missing_outputs

        problems = {i: all_problems[str(i)] for i in callback_context.state["missing_outputs"][0:min(k, len(callback_context.state["missing_outputs"]))]} #每轮每个field至多生成k题
        callback_context.state["total_tasks"] = len(problems)
        callback_context.state["current_tasks"] = problems
        callback_context.state["all_tasks"] = callback_context.state["current_tasks"]
        return
    return extract_problems


def set_solver_session_state(config: dict = {}):
    read_planner_result = set_session_state(config)
    def extract_problems(callback_context: CallbackContext):
        """
        Generate tasks from the planner agent's response, save it to state and file.
        """
        read_planner_result(callback_context)
        agent_name = callback_context.agent_name
        print(f"[Callback] After model call for agent: {agent_name}")

        results = {}
        base_path = Path(callback_context.state['field_directory']) 

        question_list_file = Path(callback_context.state['field_directory']) / "question_list.json"
        if question_list_file.exists():
            with open(f"{question_list_file}", "r") as f:
                all_problems = json.load(f)
        else:
            error_msg = f"[CRITICAL ERROR] Question list file not found: {question_list_file}"
            print(error_msg)
            print(f"[ERROR] Field directory: {callback_context.state.get('field_directory', 'unknown')}")
            print(f"[ERROR] Cannot continue without existing question list file.")
            raise FileNotFoundError(error_msg)
        
        callback_context.state['num_total_problems'] = len(all_problems)

        if not base_path.exists():
            print(f"Error: Directory {Path(callback_context.state['field_directory'])} does not exist")
            return results
        
        # Get all subdirectories with integer names
        problems_des = {}
        for item in base_path.iterdir():
            if item.is_dir() and item.name.isdigit():
                dir_number = int(item.name)
                json_file = item / "generator_output.json"
                if json_file.exists():
                    try:
                        with open(item / "log.json", "r", encoding="utf-8") as f:
                            log = json.load(f)
                        generator_model = log["generator_agent"]["model"].rsplit('/')[-1]
                        new_config = load_config(config["model_path"]) | {"model_path": config["model_path"]}
                        solver_model = new_config["agent"]["solver_model"].rsplit('/')[-1]
                        if generator_model == solver_model:
                            print(f"✗ Skipping directory {item} as generator and solver models are the same: {generator_model}")
                            continue
                        else:
                            answer_json_files = any(item.glob("solver_output-*.json"))
                            if answer_json_files:
                                try:
                                    with open(item / "log.json", "r", encoding="utf-8") as f:
                                        log = json.load(f)
                                    solver_models = [solvers["model"].rsplit('/')[-1] if isinstance(solvers.get("model"), str) else None for solvers in log["solver_agent"]]
                                    new_config = load_config(config["model_path"]) | {"model_path": config["model_path"]}
                                    solver_model = new_config["agent"]["solver_model"].rsplit('/')[-1]
                                    if solver_model in solver_models:
                                        print(f"✗ Skipping directory {item} as solver model are repeated: {solver_model}")
                                        continue
                                except Exception as e:
                                    print(f"Error comparing solver models in directory {item}: {e}")
                        filter_data = new_config.get("filter", {}).get("solver", {})
                        if filter_data:
                            if not all(
                                (log.get(key) in value if isinstance(value, list) else log.get(key) == value)
                                for key, value in filter_data.items()
                            ):
                                continue
                    except Exception as e:
                        print(f"Error comparing generator and solver agents in directory {item}: {e}")

                    with open(json_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    
                    # Extract problem and answer (and solution if available)
                    problem = data.get("problem")
                    solution = data.get("solution")
                    answer = data.get("answer")
                    callback_context.state[f"task_output:{dir_number}"] = {
                        "task_id": dir_number,
                        "problem": problem,
                        "solution": solution,
                        "answer": answer,
                    }
                    problems_des[dir_number] = all_problems[str(dir_number)]
                    print(f"✓ Successfully read data from directory {dir_number}")
        
        callback_context.state["total_tasks"] = len(problems_des)
        callback_context.state["current_tasks"] = problems_des
        callback_context.state["all_tasks"] = callback_context.state["current_tasks"]
        return
    return extract_problems


def set_problem_solver_session_state(config: dict = {}):
    read_planner_result = set_session_state(config)
    def extract_problems(callback_context: CallbackContext):
        """
        Generate tasks from the planner agent's response, save it to state and file.
        """
        read_planner_result(callback_context)
        agent_name = callback_context.agent_name
        print(f"[Callback] After model call for agent: {agent_name}")

        results = {}
        base_path = Path(callback_context.state['field_directory']) 

        problem_list_file = Path(callback_context.state['field_directory']) / "problem_list.json"
        if problem_list_file.exists():
            with open(f"{problem_list_file}", "r") as f:
                all_problems = json.load(f).get("problems")
        else:
            error_msg = f"[CRITICAL ERROR] problem list file not found: {problem_list_file}"
            print(error_msg)
            print(f"[ERROR] Field directory: {callback_context.state.get('field_directory', 'unknown')}")
            print(f"[ERROR] Cannot continue without existing problem list file.")
            raise FileNotFoundError(error_msg)
        
        callback_context.state['num_total_problems'] = len(all_problems)

        if not base_path.exists():
            print(f"Error: Directory {Path(callback_context.state['field_directory'])} does not exist")
            return results
        
        # Get all subdirectories with integer names
        problems_des = {}

        for i in range(len(all_problems)):
            dir_number = i
            item = base_path / f"{i}"
            if not item.exists():
                item.mkdir()
            answer_json_file = item / "solver_output.json"
            if not answer_json_file.exists():
                problem = all_problems[i].get("question")
                solution = all_problems[i].get("solution", "")
                answer = all_problems[i].get("answer")
                callback_context.state[f"task_output:{dir_number}"] = {
                    "task_id": dir_number,
                    "problem": problem,
                    "solution": solution,
                    "answer": answer,
                }
                problems_des[dir_number] = problem[0:50]+"..."
                print(f"✓ Successfully read data from directory {dir_number}")

        callback_context.state["total_tasks"] = len(problems_des)
        callback_context.state["current_tasks"] = problems_des
        callback_context.state["all_tasks"] = callback_context.state["current_tasks"]
        return
    return extract_problems



def init_solver_agent(config, llm_config, name, task_id):
    solver_agent = _init_solver_agent(config, llm_config, name, task_id)
    worker_agent = SequentialAgent(
        name=f"worker_agent_{name}",
        description="Execute the problem generation and solving process",
        sub_agents=[solver_agent],
        after_agent_callback=update_result,
    )
    return worker_agent

def init_generator_solver_agent(config, llm_config, name, task_id):
    generator_agent = _init_generator_agent(config, llm_config, name, task_id)
    solver_agent = _init_solver_agent(config, llm_config, name, task_id)
    worker_agent = SequentialAgent(
        name=f"worker_agent_{name}",
        description="Execute the problem generation and solving process",
        sub_agents=[generator_agent, solver_agent],
        after_agent_callback=update_result,
    )
    return worker_agent

class ParallelWorkersAgent(BaseAgent):
    """Distributes tasks and dynamically creates a ParallelAgent."""
    POOL: ClassVar[List[str]] = ["w0", "w1", "w2", "w3", "w4"]
    _config: any = PrivateAttr()
    _llm_config: any = PrivateAttr()
    def __init__(self, config, llm_config, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._config = config
        self._llm_config = llm_config
    async def _run_async_impl(self, ctx):
        run_id = secrets.token_hex(2)
        tasks = ctx.session.state.get("current_tasks", {})
        picked = [f"w{i}" for i in range(min(len(tasks), len(self.POOL)))]
        task_ids = list(tasks.keys())
        task_list = [(run_id, name, task_ids[i]) for i, name in enumerate(picked)]
        task_delta = {f"task:{run_id}:{name}": task_id for run_id, name, task_id in task_list} # a list of tasks to be ran
        yield Event(
            author=self.name,
            content=types.Content(role=self.name,
                   parts=[types.Part(text=f"Run {run_id} tasks {task_delta}")]),
            actions=EventActions(state_delta={"current_run": run_id, **task_delta})
        )
        if ctx.session.state.get("worker_type") == "generator":
            workers = [init_generator_agent(self._config, self._llm_config, name, task_id) for _, name, task_id in task_list]
        elif ctx.session.state.get("worker_type") == "solver":
            workers = [init_solver_agent(self._config, self._llm_config, name, task_id) for _, name, task_id in task_list]
        elif ctx.session.state.get("worker_type") == "problem_solver":
            workers = [init_solver_agent(self._config, self._llm_config, name, task_id) for _, name, task_id in task_list]
        elif ctx.session.state.get("worker_type") == "generator_solver":
            workers = [init_generator_solver_agent(self._config, self._llm_config, name, task_id) for _, name, task_id in task_list]
        parallel = ParallelAgent(
            name=f"parallel_workers_{run_id}",
            sub_agents=workers,
        )
        async for event in parallel.run_async(ctx):
            yield event


def update_tasks(callback_context: CallbackContext):
    current_tasks = callback_context.state.get("current_tasks", {})
    run_id = callback_context.state.get("current_run")
    if run_id:
        for k, v in callback_context.state.to_dict().items():
            if k.startswith("result:" + run_id + ":"):
                del current_tasks[v]
    callback_context.state["current_tasks"] = current_tasks

    if len(current_tasks) == 0:
        callback_context._event_actions.escalate = True
    return


def init_parallel_workers_agent(config, llm_config):
    return ParallelWorkersAgent(
        config=config,
        llm_config=llm_config,
        name="parallel_workers_agent",
        description="Distribute tasks and dynamically create a ParallelAgent",
        after_agent_callback=update_tasks,
    )



def init_root_agent(llm_config, config: dict = {}):
    loop_agent = LoopAgent(
        name="loop_agent",
        description="Loop the parallel workers agent until all tasks are completed",
        sub_agents=[init_parallel_workers_agent(config, llm_config)],
        max_iterations=10,
    )
    planner_agent = init_planner_agent(llm_config, config)
    root_agent = SequentialAgent(
        name="root_agent",
        description="The main agent",
        sub_agents=[planner_agent, loop_agent],
        before_agent_callback=set_session_state(config),  # Call the factory function
    )
    return root_agent

def init_loop_agent(config, llm_config):
    loop_agent = LoopAgent(
        name="loop_agent",
        description="Loop the parallel workers agent until all tasks are completed",
        sub_agents=[init_parallel_workers_agent(config=config, llm_config=llm_config)],
        max_iterations=10,
    )
    return loop_agent

def init_loop_generator_agent(llm_config, config: dict = {}):
    loop_generator_agent = init_loop_agent(config, llm_config)
    wrapped_loop_genertor_agent = SequentialAgent(
        name="root_agent",
        description="The main agent",
        sub_agents=[loop_generator_agent],
        before_agent_callback=set_generator_session_state(config),  # Call the factory function
    )
    return wrapped_loop_genertor_agent

def init_loop_solver_agent(llm_config, config: dict = {}):
    loop_solver_agent = init_loop_agent(config, llm_config)
    wrapped_loop_genertor_agent = SequentialAgent(
        name="root_agent",
        description="The main agent",
        sub_agents=[loop_solver_agent],
        before_agent_callback=set_solver_session_state(config),# Call the factory function
    )
    return wrapped_loop_genertor_agent

def init_loop_problem_solver_agent(llm_config, config: dict = {}):
    loop_solver_agent = init_loop_agent(config, llm_config)
    wrapped_loop_genertor_agent = SequentialAgent(
        name="root_agent",
        description="The main agent",
        sub_agents=[loop_solver_agent],
        before_agent_callback=set_problem_solver_session_state(config),# Call the factory function
    )
    return wrapped_loop_genertor_agent

def init_planner_agent(llm_config, config: dict = {}):
    planner_agent = _init_planner_agent(config, llm_config)
    wrapped_planner_agent = SequentialAgent(
        name="root_agent",
        description="The main agent",
        sub_agents=[planner_agent],
        before_agent_callback=set_session_state(config),  # Call the factory function
    )
    return wrapped_planner_agent

def init_topic_agent(llm_config, config: dict = {}):
    topic_agent = _init_topic_agent(config, llm_config)
    
    wrapped_planner_agent = SequentialAgent(
        name="root_agent",
        description="The main agent",
        sub_agents=[topic_agent],
        before_agent_callback=set_session_state(config)
    )
    return wrapped_planner_agent

def init_thumbnail_agent(llm_config, config: dict = {}):
    thumbnail_agent = _init_thumbnail_agent(config, llm_config)
    
    wrapped_planner_agent = SequentialAgent(
        name="root_agent",
        description="The main agent",
        sub_agents=[thumbnail_agent],
        before_agent_callback=set_session_state(config)
    )
    return wrapped_planner_agent
# Example usage
# llm_config = create_default_config()
# root_agent = init_root_agent(llm_config)
