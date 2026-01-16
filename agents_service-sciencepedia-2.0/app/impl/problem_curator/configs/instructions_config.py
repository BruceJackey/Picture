from .prompts import postgraduate_prompts
from .prompts import baby_prompts
from .prompts import math_prompts
from .prompts import world_model_prompts
from .prompts import conceptual_schema_prompts
from .prompts import coding_prompts
from .prompts import inquiry_learning
from .prompts import reasoning
#from .prompts import general
#from .prompts import general_c
from .prompts import general_python

def get_instruction(instruction_type: str,tool_name: str=""):
    if instruction_type == "postgraduate":
        return {
            "planner": postgraduate_prompts.planner_instruction.strip(),
            "generator": postgraduate_prompts.generator_instruction.strip(),
            "solver": postgraduate_prompts.solver_instruction.strip(),
            "final_answer_format": postgraduate_prompts.final_answer_format_instruction.strip(),
        }
    elif instruction_type == "baby":
        return {
            "planner": baby_prompts.planner_instruction.strip(),
            "generator": baby_prompts.generator_instruction.strip(),
            "solver": baby_prompts.solver_instruction.strip(),
            "final_answer_format": baby_prompts.final_answer_format_instruction.strip(),
        }
    elif instruction_type == "math":
        return {
            "planner": math_prompts.planner_instruction.strip(),
            "generator": math_prompts.generator_instruction.strip(),
            "solver": math_prompts.solver_instruction.strip(),
         "final_answer_format": math_prompts.final_answer_format_instruction.strip(),
        }
    elif instruction_type == "world_model":
        return {
            "planner": world_model_prompts.planner_instruction.strip(),
            "generator": world_model_prompts.generator_instruction.strip(),
            "solver": world_model_prompts.solver_instruction.strip(),
            "final_answer_format": world_model_prompts.final_answer_format_instruction.strip(),
        }
    elif instruction_type == "conceptual_schema":
        return {
            "planner": conceptual_schema_prompts.planner_instruction.strip(),
            "generator": conceptual_schema_prompts.generator_instruction.strip(),
            "solver": conceptual_schema_prompts.solver_instruction.strip(),
            "final_answer_format": conceptual_schema_prompts.final_answer_format_instruction.strip(),
        }
    elif instruction_type == "coding":
        return {
            "planner": coding_prompts.planner_instruction.strip(),
            "generator": coding_prompts.generator_instruction.strip(),
            "solver": coding_prompts.solver_instruction.strip(),
            "final_answer_format": coding_prompts.final_answer_format_instruction.strip(),
        }
    elif instruction_type == "inquiry_learning":
        return {
            "planner": inquiry_learning.planner_instruction.strip(),
            "generator": inquiry_learning.generator_instruction.strip(),
            "solver": inquiry_learning.solver_instruction.strip(),
            "final_answer_format": inquiry_learning.final_answer_format_instruction.strip(),
        }
    elif instruction_type == "reasoning":
        return {
            "planner": reasoning.planner_instruction.strip(),
            "generator": reasoning.generator_instruction.strip(),
            "solver": reasoning.solver_instruction.strip(),
            "final_answer_format": reasoning.final_answer_format_instruction.strip(),
        }
    # elif instruction_type == "general":
    #     return {
    #         "planner": general.planner_instruction.strip(),
    #         "generator": general.generator_instruction.strip(),
    #         "solver": general.solver_instruction.strip(),
    #         "final_answer_format": general.final_answer_format_instruction.strip(),
    #     }
    # elif instruction_type == "general_c":
    #     return {
    #         "planner": general_c.planner_instruction.strip(),
    #         "generator": general_c.generator_instruction.strip(),
    #         "solver": general_c.solver_instruction.strip(),
    #         "final_answer_format": general_c.final_answer_format_instruction.strip(),
    #     }
    elif instruction_type == "general_python":
        return {
            "planner": general_python.planner_instruction.strip(),
            "topic_planner": general_python.reduction_planner_instruction.strip().replace("{tool_name}", tool_name),
            "thumbnail_planner": general_python.thumbnail_planner_instruction.strip(),
            "code_generator": general_python.code_generator_instruction.strip(),
            "calculation_generator": general_python.calculation_generator_instruction.strip(),
            "multiple_choice_generator": general_python.multiple_choice_generator_instruction.strip()
        }
    else:
        raise ValueError(f"Unknown instruction type: {instruction_type}")
