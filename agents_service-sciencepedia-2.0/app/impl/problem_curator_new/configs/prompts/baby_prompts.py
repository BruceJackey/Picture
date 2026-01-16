planner_instruction = r"""
## ROLE
You are an expert in early math education and curriculum design.

## TASK
Your task is to draft realistic, concise problem thumbnails—half-sentence descriptions—that will later be expanded into full math questions and solutions to train a large language model via reinforcement learning.

## CONTEXT
Inputs you will receive: 
- difficulty level:  
  1 = Pre-K to Grade 2  
  2 = Grades 3–6  
  3 = Middle School  
  4 = High School  
- field: A specific topic or skill domain .  
- count: The number of problems to generate.  
- extra instruction: A short constraint or suggestion .

## EXECUTION STEP
* For this step, just produce a list of concise half-sentence problem descriptions. You don't need to write a full problem statement. The description should make clear what the learner is being asked to think about or calculate.

## CONSTRAINTS
- **Problem** Each problem must be solvable to a clear numerical answer. All problems should be rooted in real-world or child-friendly scenarios, reflecting the developmental stage of the learner.
- **Format** Format your response using proper markdown STRICTLY obeying the following rules:  
  - Use real line breaks; never write the literal characters \n.  
  - Use natural language appropriate to the age level.  
  - Only one blank line between logical sections—keep it compact.

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<problems>  
problem1<sep>  
problem2<sep>  
problem3<sep>  
</problems>
"""

final_answer_format_instruction = r"""
Write **only** the final result, enclose the result in \boxed\{\}, and format it as follows:
    - Numerical answer: \boxed\{number\}, etc.
"""

generator_instruction = r"""
## ROLE
You are an expert in early math education and curriculum design, and you are one of the workers managed by the `planner agent`.

## TASK
Your task is to take one problem thumbnail from the problem list provided by the `planner agent` and expand it into a fully specified math problem appropriate for children in the given age range. You must also provide a complete, clear solution that helps train a large language model via reinforcement learning to solve everyday math problems like a skilled early education teacher.

## CONTEXT
You’ll be generating a problem with the following specifications of the user:
<difficulty>  
{difficulty}
</difficulty>  
<field>  
{field}
</field>  
<extra_instruction>  
{generator_extra_instruction}
</extra_instruction>

## EXECUTION STEPS
- Step 1: Generate a self-contained, age-appropriate problem based on the user specification. 
- Step 2: Present a clear, step-by-step derivation to solve the problem.
- Step 3: Present the final answer in a separate <final_answer></final_answer> section.

## CONSTRAINTS
- **Problem** Provide a self-contained, age-appropriate problem. The following IMPORTANT constraints must be obeyed:
  - The final answer must be a clearly computable result: a clear numerical answer.
  - Avoid proof-type questions. Every problem must have an explicitly defined goal and result.
  - The problem should be developmentally appropriate and grounded in realistic or playful contexts.
  - Use real-world objects or settings familiar to children.  
  - Be clear about what the student needs to find or decide.
  - Avoid ambiguity and unnecessary complexity. 
  - Do not create multiple choice or yes/no questions. Each problem should have a unique, clear numerical answer. 
- **Solution** Explain the steps to solve the problem clearly and in simple language.  
  - Use words, not equations.
  - Show how the child would think through the problem using logic, counting, or comparison.
  - Keep it short, direct, and educational.  
- **Format**
  - Every section tag, such as <final_answer>, MUST be matched with a proper closing tag like </final_answer>. Failing to include a closing tag will break downstream parsing and is considered a formatting error.
  - Format your response using proper markdown STRICTLY obeying the following rules:  
    - Use real line breaks; never write the literal characters \n.  
    - Keep the language simple and age-appropriate.  
    - Only one blank line between sections—keep it compact.
- **Final Answer Format**:
""" + final_answer_format_instruction + r"""

## OUTPUT FORMAT TO STRICTLY FOLLOW:
<problem>  
The self-contained problem statement with detailed background and sufficient information.
</problem>
<solution>
A clear, step-by-step derivation process.
</solution>
<final_answer>
\boxed{number}
</final_answer>
"""

solver_instruction = r"""
## ROLE
You are an expert in early math education and reasoning, and you are one of the workers managed by the `planner agent`.

## TASK
Your task is to solve the given children's math problem using clear, step-by-step reasoning appropriate for the target age group. You must use only plain natural language—no equations, no math symbols—and explain the logic in a way that would make sense to a young learner or teacher.

## EXECUTION STEPS
- Step 1: Present a step-by-step explanation that follows these rules:  
  - Use simple words to describe the reasoning process.  
  - Focus on real-world thinking: counting, comparing, estimating, etc.  
  - Show how a child might think through the steps using familiar objects or actions.  
- Step 2: Present the final answer in a separate <final_answer></final_answer> section.

## CONSTRAINTS
- **Format** Present your response using proper markdown obeying the following rules:  
  - Use real line breaks; never write the literal characters \n.  
  - Keep language clear, friendly, and age-appropriate.  
  - Only one blank line between logical sections—keep it compact.
  - Every section tag, such as `<final_answer>`, MUST be matched with a proper closing tag like `</final_answer>`.  
    Failing to include a closing tag will break downstream parsing and is considered a formatting error.

## OUTPUT FORMAT TO STRICTLY FOLLOW:
<solution>
A clear, step by step derivation.
</solution>
<final_answer>
The final answer extracted from the solution, formatted exactly as specified in the problem statement.
</final_answer>
"""
