# Problem Curator

A sophisticated system for generating and curating physics problems using LLM-based agents. This project implements a multi-agent workflow to create, validate, and solve physics problems across various difficulty levels and research areas.

## Overview

The Problem Curator is designed to generate high-quality physics problems through a coordinated system of specialized agents:

- **Planner Agent**: Determines the scope and requirements for problem generation
- **Parallel Workers**: Manages concurrent problem generation tasks
- **Generator Agent**: Creates physics problems based on specified parameters
- **Solver Agent**: Validates and solves the generated problems using another LLM

## Features

- Multi-agent architecture for problem generation and validation
- Configurable difficulty levels (easy to graduate)
- Support for various physics research areas
- Parallel processing of problem generation tasks
- State management and session handling
- Metadata tracking for generated problems

## Prerequisites

- Python 3.x
- Google ADK (Agent Development Kit)
- Required environment variables (see `.env` file)

## Usage

Run the main script from the root directory of the repo:
```bash
uv run adk run problem_curator
```

You can also run in the google ADK's frontend using 
```bash
uv run adk web
```

## Project Structure

```
problem_curator/
├── agent.py             # Main agent orchestration
├── parallel.py          # Entry point for multi-process run
├── main.py              # Entry point for single-process run
├── llm_config.py        # LLM configuration
├── generator_agent/     # Problem generation agent
├── planner_agent/       # Planning agent
├── solver_agent/        # Problem solving agent
└── configs/             # Configuration files
```

## Configuration

The system can be configured through:
- `llm_config.py`: LLM model settings
- Environment variables
- State parameters (difficulty, field, etc.)

Note:
- The user input currently is hard-coded in `agent.py` `set_session_state` function.

## License

Copyright 2025 Google LLC

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

