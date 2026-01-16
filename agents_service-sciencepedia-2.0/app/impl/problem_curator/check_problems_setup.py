#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
#---------------------------------------------------------------------------------------------------
This program checkes setups of all field directories under a raw directory, including whether:
    * field directory name has been sanitized
    * metadata.json and question_list.json are present
    * metadata.json count equals number of questions in question_list.json
    * question index is in order
    * question item length is between 50 and 500 (for valid short sentence describing the question)
    * problem directory number is included in the question keys
If not, then one need to manually fix it to ensure independent agent works correctly.

To check problem setups in the the raw directory containing field directories of a
subject, simply supply the raw directory path and then run:

    python check_problems_setup.py ~/Projects/SiliconEinstein/many_body_physics/raw

#---------------------------------------------------------------------------------------------------
"""
import re
import sys
import json
import argparse
import unicodedata
from pathlib import Path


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


def check_field_dir_setup(field_dir=None):
    if field_dir is None:
        field_dir = Path.cwd()
    else:
        if not Path(field_dir).is_dir():
            sys.exit(f"Error: field directory '{Path(field_dir).name}' does not exist")
        elif not any(field_dir.iterdir()):
            sys.exit(f"Error: field directory '{Path(field_dir).name}' is empty")

    print(f"--------------------------------------------------------------------------")
    print(f">>> checking {Path(field_dir).name} setup: ")
    print(f"--------------------------------------------------------------------------")

    try:
        with open(f"{field_dir}/metadata.json", "r") as f:
            metadata = json.load(f)
        count = int(metadata.get("count"))
    except Exception as e:
        sys.exit(f"Error reading metadata.json: {e}")

    field = metadata["field"]
    if unicodedata.normalize("NFC", Path(field_dir).name) != get_dir_name_of_field(field):
        sys.exit(f"{Path(field_dir).name} not standard, fix it!")

    try:
        with open(f"{field_dir}/question_list.json", "r") as f:
            questions = json.load(f)
        question_number = len(questions)
    except Exception as e:
        sys.exit(f"Error reading question_list.json: {e}")

    if count != question_number:
        sys.exit(f" count != question_number in {Path(field_dir).name}: {count} != {question_number}") 

    iquestion_list = sorted([int(key) for key in questions.keys()])
    if iquestion_list != list(range(count)):
        sys.exit(f" question index not in order in {Path(field_dir).name}") 

    for key, val in questions.items():
        if len(val) <= 40 or len(val) >= 500:
            sys.exit(f"abnormal question item {key} ")

    for problem_dir in Path(field_dir).iterdir():
        if problem_dir.is_dir():
            if problem_dir.name not in questions.keys():
                sys.exit(f" dir index {problem_dir.name} not in question_list in {field_dir.name}") 

    print(f" passed ✓ \n\n")


def check_all_field_dir_setup(raw_dir):
    for field_dir in Path(raw_dir).iterdir():
        if field_dir.is_dir():
            check_field_dir_setup(field_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('raw_dir', type=str, help="the path to raw dir containing field directories")
    args = parser.parse_args()

    check_all_field_dir_setup(args.raw_dir)
