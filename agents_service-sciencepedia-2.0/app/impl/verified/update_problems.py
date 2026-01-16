#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sys
import json
import hashlib
import argparse
import unicodedata
from pathlib import Path
from datetime import datetime


def get_problems_hash_list(json_file):
    with open(json_file, "r", encoding="utf-8") as f:
        json_data = json.load(f)
    problems = json_data.get("problems", [])

    hash_list = []
    for problem in problems:
        question = str(problem.get("question", ""))
        question = unicodedata.normalize('NFKC', question).strip()
        hashval = hashlib.sha256(question.encode("utf-8")).hexdigest()
        hash_list.append(hashval)
    return hash_list


def get_unique_items_indices(item_list):
    """
    Give a list with possibly duplicated items, return the unique items and their indices
    """
    unique_itemes, unique_indices = set(), []
    for n, item in enumerate(item_list):
        if item not in unique_itemes:
            unique_itemes.add(item)
            unique_indices.append(n)
    return unique_itemes, unique_indices


def get_unique_problems(json_file):
    hash_list = get_problems_hash_list(json_file)
    
    with open(json_file, "r", encoding="utf-8") as f:
        json_data = json.load(f)
    problems = json_data.get("problems", [])

    _, unique_indices = get_unique_items_indices(hash_list)
    unique_problems = [problems[n] for n in unique_indices]

    return unique_problems


def create_json_file_with_unique_problems(json_file, overwrite = False):
    """ 
    create a json file with unique problems. If overwrite True, update the original
    file in place; otherwise, create a new file with _unique suffix.
    """
    with open(json_file, "r", encoding="utf-8") as f:
        json_data = json.load(f)

    unique_problems = get_unique_problems(json_file)

    json_data_updated = {}
    for key, val in json_data.items():
        if key == "problems":
            json_data_updated["problems"] = unique_problems
        else:
            json_data_updated[key] = val
    
    if overwrite:
        output_file = json_file
    else:
        output_file = Path(json_file).with_name(f"{Path(json_file).stem}_unique{Path(json_file).suffix}")

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(json_data_updated, f, ensure_ascii=False, indent=4)



def get_problems_delta_union(json_file_old, json_file_new):
    """
    get delta and union with problems unique in both 
    """
    hash_list_old = get_problems_hash_list(json_file_old)
    hash_list_new = get_problems_hash_list(json_file_new)

    with open(json_file_old, "r", encoding="utf-8") as f:
        old_problems = json.load(f).get("problems", [])
    with open(json_file_new, "r", encoding="utf-8") as f:
        new_problems = json.load(f).get("problems", [])

    # problme_union with unique problems 
    unique_hashes, problems_union = [], []
    for n, hash in enumerate(hash_list_old):
        if hash not in unique_hashes:
            unique_hashes.append(hash)
            problems_union.append(old_problems[n])

    problems_delta = []
    for n, hash in enumerate(hash_list_new):
        if hash not in unique_hashes:
            unique_hashes.append(hash)
            problems_delta.append(new_problems[n])
            problems_union.append(new_problems[n])

    print("--------------------------------------------------------------")
    print(f"   new problems  : {len(problems_delta)}")
    print(f" unique problems : {len(problems_union)} / {len(hash_list_new)}")

    return problems_delta, problems_union


def write_file_delta_union(json_file_old, json_file_new):
    problems_delta, problems_union = get_problems_delta_union(json_file_old, json_file_new)

    with open(json_file_new, "r", encoding="utf-8") as f:
        json_data_new = json.load(f)

    # Build json delta data and write file 
    json_data_delta = {}
    for key, val in json_data_new.items():
        if key == "problems":
            json_data_delta["problems"] = problems_delta
        elif key == "extra_info":
            json_data_delta["extra_info"] = {
                "name": "theoretical_physics",
                "description": "quantum many-body physics",
                "version": "1.0",
                "created_at": datetime.now().isoformat(),
                "source": "",
                "total_problems": len(problems_delta)
            }
        else:
            json_data_delta[key] = val

    n = len(problems_delta)
    output_path = Path(json_file_new).with_name(f"problems_delta_{n}.json")
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(json_data_delta, f, ensure_ascii=False, indent=2)
    print(f" delta saved to: {output_path}")

    n = len(problems_union)
    output_path = Path(json_file_new).with_name(f"problems_total_{n}.json")
    #--------------------------------------------------------------------------
    # skip if file already exists, especially in the future where problems 
    # are unique and the same name simply means the same file
    #--------------------------------------------------------------------------
    if output_path.exists():
        print(f" Skipped file write: already exists: {output_path.name}")
        return 

    # Build total json (old + new, all unique)
    json_data_union = {}
    for key, val in json_data_new.items():
        if key == "problems":
            json_data_union["problems"] = problems_union
        elif key == "extra_info":
            json_data_union["extra_info"] = {
                "name": "theoretical_physics",
                "description": "quantum many-body physics",
                "version": "1.0",
                "created_at": datetime.now().isoformat(),
                "source": "",
                "total_problems": len(problems_union)
            }
        else:
            json_data_union[key] = val

    with output_path.open("w", encoding="utf-8") as f:
        json.dump(json_data_union, f, ensure_ascii=False, indent=2)
    print(f" total saved to: {output_path}")


def main():
    parser = argparse.ArgumentParser( description="generate json files with delta & total problems")
    parser.add_argument("old", help="path to old problems json file")
    parser.add_argument("new", help="path to new problems json file")
    args = parser.parse_args()

    write_file_delta_union(args.old, args.new)

if __name__ == "__main__":
    main()
