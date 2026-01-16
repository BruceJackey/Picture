#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os
import re
import argparse
import subprocess
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(override=True)
from multiprocessing import Pool, cpu_count, current_process
from problem_curator.create_problems_config import create_parallel_problems_config

def run_process_for_config(agent, problem_config_file, model_config_file):
    """
    Worker function to execute the main script for a single configuration file.
    This function is designed to be run in a separate process.
    """
    process_name = current_process().name
    print(f"--- Starting {process_name} for config file: {problem_config_file} ---")

    # Construct the command to run your existing main script.
    command = [
        "uv", "run", "-m", "problem_curator.main",
        "-a", agent,
        "-f", problem_config_file,
        "-m", model_config_file
    ]

    try:
        # Execute the command as a separate process.
        # `capture_output=True` stores stdout/stderr.
        # `text=True` decodes them as text.
        # `check=False` prevents raising an exception on non-zero exit codes so we can handle it.
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False
        )

        if result.returncode == 0:
            print(f"✅ Successfully finished process for {problem_config_file}")
        else:
            # Print the detailed error message from the subprocess
            error_message = f"❌ {problem_config_file} failed with exit code {result.returncode}."
            detailed_error = f"""
            {error_message}
            ------------------- STDERR from main.py -------------------
            {result.stderr}
            -----------------------------------------------------------
            """
            print(detailed_error)
            with open("error.log", "a") as f:
                f.write(detailed_error + "\n")

        return (problem_config_file, "Success")

    except Exception as e:
        # This catches errors in the runner script itself, not the subprocess.
        error_message = f"critical error while trying to run the process for {problem_config_file}:\n{e}"
        print(f"CRITICAL ERROR: {error_message}")
        return (problem_config_file, "Failure")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Parallel Problem Curator - Generate and solve problems in parallel")
    parser.add_argument(
        '-a', '--agent', 
        choices=['planner', 'generator', 'solver', "problem_solver", "generator_solver"],
        default='generator',
        help='Specify which worker agent to use (default: generator)'
    )
    parser.add_argument(
        '-m', '--model_config_file',
        default="./problem_curator/configs/model_config.json",
        help='Path to the model configuration file.'
    )
    args = parser.parse_args()
    agent = args.agent
    model_config_file = args.model_config_file

    print("Starting parallel processes execution of Problem Curator...")
    # number of parallel processes to run
    num_processes = min(cpu_count(), 100)

    # distribute the fields in create_problems_config.py across num_processes
    configs_dir = "./problem_curator/configs/"
    pattern = re.compile(r"^problems_config-\d+\.json$")
    for json_path in Path(configs_dir).glob("problems_config-*.json"):
        if not pattern.fullmatch(json_path.name):
            continue
        try:
            json_path.unlink()
            print(f"Deleted {json_path}")
        except Exception as e:
            print(f"Failed to delete {json_path}: {e}")
    
    create_parallel_problems_config(num_processes, model_config_file, configs_dir)

    # Find all problems_config json files in the configs_dir directory
    problems_config_file_list = [ f for f in os.listdir(configs_dir) if pattern.fullmatch(f) ]
    problems_config_file_list = [ configs_dir + f for f in problems_config_file_list ]
    
    # reset the error.log for new parallel run
    with open("error.log", "w") as f:
        f.write("")

    print(f"Initializing a pool of {num_processes} worker processes.")
    # create a pool of worker processes.
    configs = [(agent, problems_config_file, model_config_file) for
               problems_config_file in problems_config_file_list]
    with Pool(processes=num_processes) as pool:
        results = pool.starmap(run_process_for_config, configs)
