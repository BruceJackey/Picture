#!/usr/bin/env python
# -*- coding: utf-8 -*-
import re
import sys
import json
import unicodedata
from pathlib import Path

# ------------------------------------------------------------------------------
#  User supplied parameters section:  the subject MUST align with fields
# ------------------------------------------------------------------------------
count = 10
difficulty = "Kindergarten"
subject = "world_model"
instruction_type = "world_model"

fields = [
    "rock",
    "stone",
    "pebble",
    "boulder",
    "sand",
    "soil",
    "dirt",
    "clay",
    "mud",
    "dust"
]

agent = {
    "planner_model_provider": "openrouter",
    "planner_model": "deepseek-r1-0528",
    "generator_model_provider": "openrouter",
    "generator_model": "deepseek-r1-0528",
    "solver_model_provider": "volcengine",
    "solver_model": "doubao-seed-1-6-250615"
}
max_completion_tokens = 8192

planner_extra_instruction = "Please cover a diverse topics related to it."
generator_extra_instruction = ""


# ------------------------------------------------------------------------------
# utility functions section
# ------------------------------------------------------------------------------
def get_field_directory_names(raw_dir):
    field_directory_names = []
    for field_dir in Path(raw_dir).iterdir():
        if field_dir.is_dir():
            name = unicodedata.normalize("NFC", field_dir.name)
            field_directory_names.append(name)
    return field_directory_names


def get_dir_name_of_field(field):
    """
    get the generated directory name of a field
    """
    # strip '-' and space, and remove (xxx)
    field = re.sub(r'\([^)]*\)', '', field.strip(" -"))
    # Wick's theorem -> Wick theorem
    field = field.replace("'s", "").replace("’s", "")
    # repalce mutiple spaces with a single one
    field = ' '.join(field.strip().split())
    # 1/N expansion -> 1_N_expansion
    field = field.replace(" ", "_").replace("/", "_")
    # remove special characters
    to_remove = "'’*,.:%!&^$#\\\"()[]{}"
    field = field.translate(str.maketrans("", "", to_remove))
    # for cross-platform compatibility
    dir_name = unicodedata.normalize("NFC", field)
    return dir_name


def testing(fields, raw_dir):
    """
    get dir names of fields check whether in current field directory names.
    useful for subsequent runs to make sure all fields have been covered.
    """
    field_directory_names = get_field_directory_names(raw_dir)
    for field in fields:
        dir_name = get_dir_name_of_field(field)
        if dir_name not in field_directory_names:
            print(f" -------------")
            print(f" [Warning:  {field} ] ==>  [ {dir_name} ] not found in current directory names!\n")


def create_problems_config(fields, model_config_path=None, output_file=None):
    """create a single problems config file from fields list."""

    if output_file is None:
        output_file = Path("./configs/problems_config.json")
    if model_config_path is None:
        model_config_path = Path("./configs/model_config.json")

    with open(model_config_path, "r", encoding="utf-8") as f:
        model_config = json.load(f)
    subject_list = model_config.get("subject_list", {})
    if subject not in subject_list:
        sys.exit(f"Error: subject {subject} not in current subject_list, check {model_config_path}.")
    model_config["agent"] = agent
    model_config["max_completion_tokens"] = max_completion_tokens

    with open(model_config_path, "w", encoding="utf-8") as f:
        json.dump(model_config, f, ensure_ascii=False, indent=4)

    problems = []
    for field in fields:
        problem = {
            "count": count,
            "subject": subject,
            "field": field,
            "difficulty": difficulty,
            "instruction_type": instruction_type,
            "planner_extra_instruction": planner_extra_instruction,
            "generator_extra_instruction": generator_extra_instruction
        }
        problems.append(problem)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(problems, f, ensure_ascii=False, indent=4)
    return


def create_parallel_problems_config(num_processes, model_config_path, configs_dir):
    """create a series of problems config files for parallel processes."""

    with open(model_config_path, "r", encoding="utf-8") as f:
        model_config = json.load(f)
    subject_list = model_config.get("subject_list", {})
    if subject not in subject_list:
        sys.exit(f"Error: subject {subject} not in current subject_list, check your model_config.json file.")
    model_config["agent"] = agent
    model_config["max_completion_tokens"] = max_completion_tokens

    with open(model_config_path, "w", encoding="utf-8") as f:
        json.dump(model_config, f, ensure_ascii=False, indent=4)

    # evenly distribute the tasks
    Path(configs_dir).mkdir(exist_ok=True)
    n, m = divmod(len(fields), num_processes)
    end = 0
    for i in range(num_processes):
        start = end
        end = start + n + (1 if i < m else 0)
        output_file =  Path(configs_dir) / f"problems_config-{i}.json"
        create_problems_config(fields[start:end], model_config_path, output_file)
    return 


if __name__ == "__main__":
    # for single problems_config.json & single process run
    create_problems_config(fields)
