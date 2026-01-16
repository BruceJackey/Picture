# MCP Server Introduction

The MCP server provides tools for interacting with the core functionalities provided by SciencePedia, enabling modularity and interoperability.

## Article writer  (Plato Agent Functionality)

The `generate_article` tool encapsulates the functionality of the Plato agent, designed to synthesize scientific articles based on specified criteria. 


## Problem Generation and Solving (Socrates Agent Functionality)

The `generate_problems` and `solve_problems` tools collectively implement the core functionality of the Socrates agent described in the main text. These tools support the Socratic method used in constructing the LCoT knowledge base by generating relevant questions (problems) and their corresponding detailed solutions based on first principles, facilitating the generation and cross-validation of LCoT entries.

The `generate_problems` tool generates a set of problems within a specified scientific domain.

The `solve_problems` tool takes existing problems and generates independent solutions, typically used for cross-validation against the solutions from `generate_problems`.

## Code Execution (Runtime Utilities)
The following tools provide a lightweight, sandboxed runtime for executing short code snippets and computing scores at scale. They are typically used to (i) validate algorithmic steps produced in problem solutions for cross–validation within the LCoT pipeline, (ii) run quick numerical experiments, and (iii) batch–score candidate solutions.

The `list_supported_languages` tool enumerates the programming languages currently available in the MCP server runtime.

The `execute_code` tool execute a single code snippet in the specified language.

The `execute_codes_parallel` tool execute multiple code snippets in parallel.

The `compute_score_parallel` tool execute `compute_score` function in parallel for multiple solutions.
