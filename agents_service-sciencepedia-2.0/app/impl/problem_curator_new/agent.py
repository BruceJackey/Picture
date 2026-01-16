import os
import json
import secrets
from pathlib import Path
from typing import ClassVar, List, Callable

from google.adk.events import Event, EventActions
from google.adk.agents import BaseAgent, ParallelAgent, SequentialAgent, LoopAgent
from google.genai import types
from google.adk.agents.callback_context import CallbackContext

from .utils import load_config, normalized_name

from .planner_agent.agent import _init_topic_agent, _init_thumbnail_agent
from .generator_agent.agent import _init_generator_agent
from .solver_agent.agent import _init_solver_agent
from .assessor_agent import _init_assessor_agent

def set_session_state(config):
    def callback(callback_context: CallbackContext):
        model_config = load_config(config["model_path"])
        if config.get("subject", ""):
            subject = config.get("subject", "")
#            if subject not in model_config.get("subject_list", []):
#                raise ValueError(f"[ERROR] Invalid subject : {subject}")
        else:
            raise ValueError("[ERROR] Subject is not specified in the configuration.")
        if callback_context.state.get("subject") != subject:
            callback_context.state['subject'] = subject.removesuffix("_graduate").removesuffix("_undergraduate").replace("_", " ")

        if callback_context.state.get("k") is None:
            # Future improvement: set k for every topic in problem_config (now read from model_config)
            callback_context.state['k'] = config.get("k", 1)
    
        if config.get("answer_type", ""):
            answer_type = config.get("answer_type", "")
        else:
            raise ValueError("[ERROR] answer_type is not specified in the configuration.")
        if callback_context.state.get("answer_type") != answer_type:
            callback_context.state['answer_type'] = config.get("answer_type")

        if config.get("instruction_type", ""):
            instruction_type = config.get("instruction_type", "")
        else:
            raise ValueError("[ERROR] instruction_type is not specified in the configuration.")
        if callback_context.state.get("instruction_type") != instruction_type:
            callback_context.state['instruction_type'] = instruction_type

        if config.get("problem_num", ""):
            problem_num = config.get("problem_num", "")
        else:
            raise ValueError("[ERROR] problem_num is not specified in the configuration.")
        if callback_context.state.get("problem_num") != problem_num:
            callback_context.state['problem_num'] = problem_num

        if callback_context.state.get("education_level") != config.get("education_level"):
            callback_context.state['education_level'] = "advanced_" + config.get("education_level", "")

        print(f"-----------------------------------------------------------------")
        print(f"subject: {callback_context.state['subject']}")
        print(f"education_level: {callback_context.state.get('education_level')}")
        print(f"answer_type: {answer_type}")
        print(f"instruction_type: {instruction_type}")
        print(f"-----------------------------------------------------------------")

        if callback_context.state.get("planner_extra_instruction") != config.get("planner_extra_instruction"):
            callback_context.state['planner_extra_instruction'] = config.get("planner_extra_instruction", "")

        if callback_context.state.get("generator_extra_instruction") != config.get("generator_extra_instruction"):
            callback_context.state['generator_extra_instruction'] = config.get("generator_extra_instruction", "")

        if callback_context.state.get("field") != config.get("field"):
            # update field & field_directory when field is changed in the same session
            callback_context.state['field'] = config.get("field", "")
            field = normalized_name(callback_context.state['field'])
            subject = normalized_name(subject)

            subject_path = config.get("subject_path")
            problem_directory = f"{subject_path}/{subject}/raw/{field}/{problem_num}"
            callback_context.state['problem_directory'] = problem_directory
            if not os.path.exists(problem_directory):
                os.makedirs(problem_directory)
        return
    return callback

def init_planner_agent(config, llm_config):
    topic_agent = _init_topic_agent(config, llm_config)
    thumbnail_agent = _init_thumbnail_agent(config, llm_config)
    
    wrapped_planner_agent = SequentialAgent(
        name=f"root_agent",
        description="The main agent",
        sub_agents=[topic_agent, thumbnail_agent],
        before_agent_callback=set_session_state(config)
    )
    return wrapped_planner_agent

def init_generator_agent(config, llm_config):
    generator_agent = _init_generator_agent(config, llm_config)
    
    worker_agent = SequentialAgent(
        name=f"worker_agent",
        description="Execute the problem generation and solving process",
        sub_agents=[generator_agent],
        before_agent_callback=set_session_state(config)
    )
    return worker_agent

def init_solver_agent(config, llm_config):
    solver_agent = _init_solver_agent(config, llm_config)
    
    worker_agent = SequentialAgent(
        name=f"worker_agent",
        description="Execute the problem generation and solving process",
        sub_agents=[solver_agent],
        before_agent_callback=set_session_state(config)
    )
    return worker_agent

def init_assessor_agent(config, llm_config):
    assessor_agent = _init_assessor_agent(config, llm_config)

    worker_agent = SequentialAgent(
        name=f"worker_agent",
        description="Execute the problem assessing process",
        sub_agents=[assessor_agent],
        before_agent_callback=set_session_state(config)
    )
    return worker_agent
