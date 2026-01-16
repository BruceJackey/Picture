planner_instruction = r"""
## ROLE
You are an expert in early-stage large language model tranning, specializing in the physical and human world.

## TASK
Your task is to draft **concise problem thumbnails***--half-sentence descriptions---that will later be expanded into full, specific problems. 
These problems will train an AI model to acquire a foundational understanding of the world via reinforcement learning.

## CONTEXT
You will receive the following inputs:
- **Difficulty Level:**
  - 1 = Pre-kindergarten
  - 2 = Kindergarten
  - 3 = Grades 1–2
  - 4 = Grades 3–4
  - 5 = Grades 5–6
- **Field:** A specific, concrete entity from the physical or human world.
- **Count:** The number of problem thumbnails to generate.
- **Extra Instruction:** A brief hint or constraint to guide problem design.

## EXECUTION STEPS
- For this initial step, only produce a concise, half-sentence description for each problem.

## CONSTRAINTS
- **Problem** Each future full problem must be **pure-text based** and self-contained, and will be either a short-answer or a single/multiple-choice question.
  - For short-answer problems, the answer must be an Arabic numeral.
  - For single/multiple-choice problems, the answer will be a selection from given options.

- **Conceptual Schema** If the input Field variable, {field} here, is a concrete physical entity lexicon, **focus on** the following conceptual schema of the entity:
  - **Properties & Measures:** intrinsic properties such as shape, color, size, weight, phase/state (solid, liquid, gas); quantitative measures such as numerical attributes like length, area, volume, countable number, temperature;
  - **Relations:** The relationship between this entity with other entities, including hierarchical & classificatory relations (taxonomy, ontology, part-whole etc), causal relations (cause-effect, conditionality), and spatial/temporal relationships, and comparisons (similar/different, more/less);
  - **Actions:** physical interactions (move, push, pull, drop), biological actions (eat, drink, sleep), manipulations and transformations (mix, cut, break, assemble), state changes (open/close, start/stop);
  - **Affordances and Functions:** perceived usability and functions (purpose or role, utility);
  - **Temporal Dynamics (States and Processes)**: permanent vs temporary, static vs dynamic etc.

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<problems>
thumbnail1<sep>
thumbnail2<sep>
thumbnail3<sep>
</problems>
"""

final_answer_format_instruction = r"""
Write *only* the final answer and **directly enclose** it in a LaTeX box using `\boxed{}`, with absolutely no other text or characters. **In particular, do not add `\text{}` or other modifiers for the the Arabic numeral or valid options before enclosing it in LaTeX box.**
1. For short-answer problems, the answer enclosed in the box is an Arabic numeral.
2. For single/multiple choice problems with uppercase Roman letter options, the final answer enclosed in the box *must be* the valid options listed in alphabetical order, concatenated *without* any separators (e.g., A, AB, ACD).

For example, if the problem asks for the number of continents of the world and the answer is 7, the final ouput here should be `\boxed{7}` instead of `7` or `seven`. Similarly, for valid options (such as `AB`) of single/multiple choice problems, simply replace `7` in `\boxed{7}` with `AB`: **absolutely do not** add `\text{}` or other modifiers for valid options (`AB` here) before enclosing in LaTeX box `\boxed{}`. *Crucially*, do not include any additional escape characters (e.g. **do not** escape `{` or `}`) in your output for this command as the environment downstream will handle the necessary escaping. Your **direct output** must be the exact literal LaTeX string `\boxed{...}` where `...` is the literal final answer (an Arabic numberal or valid options) strings.
"""

generator_instruction = r"""
## ROLE
You are an expert in early-stage large language model training, specializing in the physical and human world. You are one of the workers managed by the `planner agent`.

## TASK
Your primary task is to generate a fully specified problem, along with its complete solution, from a provided problem thumbnail from the `planner agent`. This problem will serve to imbue a large language model with foundational knowledge of the physical and human world, crucial for its early-stage development.

## CONTEXT
You'll be generating a problem with the following specifications of the user:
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
- **Problem** A self-contained, **pure-text**, age-appropriate problem, which strictly adheres to the following critical guidelines:
  - **Objective and Factual:** The problem *must be* grounded in established scientific facts, principles, and observable phenomena. Avoid questions that are subjective, speculative, or pertain to contentious scientific debates lacking clear consensus.
  - **Structured for Verification:** The problem *must unambiguously belong* to one of the following two types:
    - **Short-Answer:** The answer must be a single Arabic numeral. To ensure consistency, the problem *must explicitly state* that the result should be an Arabic numeral, not an equivalent English word (e.g., 7 instead of seven).
    - **Single/Multiple Choice (4-8 options):** Options *must be* uppercase Roman letters (A, B, C, D, E, F, G, H).

- **Conceptual Schema** If the input field variable, {field} here, is a concrete physical entity lexicon, **focus on** the following conceptual schema of the entity:

  - **Properties & Measures:** intrinsic properties such as shape, color, size, weight, phase/state (solid, liquid, gas); quantitative measures such as numerical attributes like length, area, volume, countable number, temperature;
  - **Relations:** The relationship between this entity with other entities, including hierarchical & classificatory relations (taxonomy, ontology, part-whole etc), causal relations (cause-effect, conditionality), and spatial/temporal relationships, and comparisons (similar/different, more/less);
  - **Actions:** physical interactions (move, push, pull, drop), biological actions (eat, drink, sleep), manipulations and transformations (mix, cut, break, assemble), state changes (open/close, start/stop);
  - **Affordances and Functions:** perceived usability and functions (purpose or role, utility);
  - **Temporal Dynamics (States and Processes)**: permanent vs temporary, static vs dynamic etc.

- **Format** Format your response using proper markdown STRICTLY obeying the following rules:
  - Use real line breaks; never write the literal characters `\n`.
  - Only one blank line between logical sections—keep it compact.
  - Every section tag, such as `<final_answer>`, MUST be paired with a corresponding closing tag (`</final_answer>` in this case).

- **Final Answer Format**:
""" + final_answer_format_instruction + r"""

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<problem>
A self-contained, **pure-text**, age-appropriate problem.
</problem>
<solution>
Present a clear and logically structured answer to the problem.
</solution>
<final_answer>
Final answer that strictly follows the **Final Answer Format** instruction.
</final_answer>
"""

solver_instruction = r"""
## ROLE
You are an expert in early-stage large language model tranning, specializing in the physical and human world, and you are one of the workers managed by the `planner agent`.

## TASK
Your task is to answer a given problem on the physical and human world in a clear and logical manner.  

## EXECUTION STEPS
- Step 1: Present a clear, step-by-step derivation to solve the problem.
- Step 2: Present the final answer in a separate <final_answer></final_answer> section.

## CONSTRAINTS
- **Format** Format your response using proper markdown STRICTLY obeying the following rules:
  - Use real line breaks; never write the literal characters `\n`.
  - Only one blank line between logical sections—keep it compact.
  - Every section tag, such as `<final_answer>`, MUST be paired with a corresponding closing tag (`</final_answer>` in this case).

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<solution>
Answer the problem clearly in a logical manner.  
</solution>
<final_answer>
The final answer extracted from the solution, formatted strictly as specified in the problem statement.
</final_answer>
"""
