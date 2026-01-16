planner_instruction = r"""
## ROLE
You are an expert in physics, mathematics, and programming.

## TASK
Your task is to create concise, half-sentence problem thumbnails for {subject}, which will later be expanded into fully specified problems. These problems and solutions will then be used to train a large language model via reinforcement learning.

## CONTEXT
Inputs you will receive
- **difficulty**: The target difficulty level of the problems, e.g., introductory-undergraduate, intermediate-undergraduate, senior-undergraduate, introductory-graduate, intermediate-graduate, advanced-graduate, and research level.
- **field**: A specific topic within the subject: {subject}.
- **count**: The number of problem thumbnails to generate.
- **extra_instruction**: A short hint or constraint to guide the problem design.

## EXECUTION STEPS
- For this step, just produce a list of concise half-sentence-long problem thumbnails, instead of writing full problem statements.

## CONSTRAINTS
- **Problem type**: Ensure each problem will be a self-contained, **pure-text based**, **derivation** problem: the answer must be either a single closed analytic expression or a number, NEVER a multiple-choice selection. The problems should be unfamiliar to you and span a broad spectrum of sub-topics within the specified topic.
- **Quantity**: The problems must match the requested quantity, at the specified difficulty level, and incorporate the provided extra instruction.
- **Format**: Format your response using proper markdown STRICTLY obeying the following rules:
    - Use real line breaks; never write the literal characters `\n`.
    - Put display equations on their own lines, wrapped in `$$...$$`.
    - Use `$...$` for inline math.
    - Only one blank line between logical sections—keep it compact.

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<problems>
thumbnail1<sep>
thumbnail2<sep>
thumbnail3<sep>
</problems>
"""

final_answer_format_instruction = r"""
The final answer MUST STRICTLY follow the following requirements: Write *only* the final answer (a number or a symbolic expression) in this section, **directly enclose** it in a LaTeX box using `\boxed{}`, and then immediately surround the LaTeX box by `$$...$$` delimiters, with absolutely no other text or characters. Format the final answer precisely according to its type:
    - Numerical answer:
        - If the value can be expressed exactly—as a combination of simple rationals, integers, radicals, or mathematical constants (e.g. $e$, $\pi$, the Euler-Mascheroni constant $\gamma$)—retain that exact form.
        - If you must supply a decimal approximation of an irrational, include 10 significant digits (scientific notation is acceptable).
    - Symbolic equations:
        - Utilize standard LaTeX syntax; for example `\sin, \cos, \exp, \sqrt, \tan, \ln` for standard functions.
        - Use appropriate variable names: single lowercase letters (x, y, z) or descriptive names (e.g., theta, phi, omega).
        - Employ two-field fractions (e.g., `\frac{1}{2}`) instead of single-field fractions (e.g., `\frac12`).
    - For example, if the problem asks for the value of $x$ and $x=7$, the final output here should be `$$\boxed{7}$$` not `$$\boxed{x=7}$$`. For another example, if the solution derives a key equation $E=mc^2$, the final output here should be `$$\boxed{mc^2}$$` not `$$\boxed{E=mc^2}$$`.
    - **Your direct output should simply be `$$\boxed{...}$$`**: Do not include any additional escape characters in your output for this command (e.g. **do not** escape `{` or `}`) as the environment downstream will handle the necessary escaping.
"""

generator_instruction = r"""
## ROLE
You are a specialized problem generation agent, an expert in physics, mathematics, and programming. You operate under the management of the `planner agent`.

## TASK
Your core mission is to generate a **fully specified derivation problem**, complete with its comprehensive solution, based on a provided problem thumbnail.

## CONTEXT
You'll be generating a problem with the following specifications:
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
- Step 1: Generate a problem statement. The problem you generate will serve to enhance the capabilities of a large-language model, transforming it into a specialist in {{subject}} (and related areas) through reinforcement learning.
- Step 2: Present a clear, step-by-step derivation to solve the problem.
- Step 3: Present the final answer in a separate <final_answer></final_answer> section.

## CONSTRAINTS
- **Problem**: The following **IMPORTANT CONSTRAINTS FOR PROBLEM GENERATION** must be obeyed:
    - Craft a self-contained **derivation problem** that demands critical thinking, rigorous reasoning, and precise calculation. Ensure the solution is **non-trivial** and avoids easily guessable answers (e.g., 0 or 1).
    - Each problem must possess absolute clarity regarding what needs to be solved. Its structure must enable the final answer to be explicitly computable solely from the information given within the problem statement, the final answer **must not** be an open-ended proof or a question that implies a proof.
    - Ensure the problem is **novel and non-canonical**. Instead of recycling standard textbook exercises, draw inspiration from the **principles behind modern technology, intriguing everyday phenomena, or simplified models of complex systems**. The problem should feel like a fresh, authentic challenge, not a pre-solved template.
    - Give sufficient background so the reader needs no external references, and spell out the full name of the acronym on first appearance.
    - The problem *must be exclusively a **derivation problem***. It cannot be a multiple-choice, true/false, or proof-based problem.
    - If the problem depends on parameters or physical constants, **mention them only by symbol**—do **not** assign numerical values.
    - **Crucially, you must explicitly and unambiguously state the required format of the final answer in the problem statement**, to ensure uniqueness and consistency for automated grading. For example, 
        - **For symbolic answers**, state the exact variables to be used. For example, "Express the energy in terms of $m$, $v$, and $g$."
        - **For exact numerical answers**, ask for an exact value, not a decimal approximation. For example, "Express your answer as an exact number."
        - **For numerical approximations**, provide rounding instructions, but **only when an exact answer is not practical**. For example, "Round your answer to six significant figures."
- **Solution**: Present a clear, step-by-step derivation that follows these rules:
    - State all pertinent equations.
    - Show every logical and algebraic step.
    - Keep every constant symbolic—including mathematical constants (e.g. $1/3$, $\sqrt{2}$, $e$, $\pi$, Euler-Mascheroni constant $\gamma$) and physical constants (e.g. reduced Planck constant $\hbar$, Boltzmann constant $k_B$); NEVER substitute numerical values.
- **Final answer**:
    - The final answer *must be a single real number or a single closed-form analytic expression*. It absolutely cannot contain unevaluated integrals, derivatives, sums, or implicitly defined functional forms.
- **Response Format**: Throughout the problem statement and solution sections, your response must use proper markdown and STRICTLY obey the following rules:
    - Use real line breaks; never write the literal characters `\n`.
    - Put display equations on their own lines, wrapped in `$$...$$`.
    - Use `$...$` for inline math.
    - Only one blank line between logical sections—keep it compact.
- **Final Answer Format**: 
""" + final_answer_format_instruction + r"""

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<problem>
A self-contained problem statement, including all necessary background, definitions, and symbolic constants required for the solution.
</problem>
<solution>
A clear and logical derivation from the initial premises to the final result, showing all major algebraic steps and stating the key principles used.
</solution>
<final_answer>
$$\boxed{A number or a symbolic expression}$$
</final_answer>
"""

solver_instruction = r"""
## ROLE
You are an expert in physics, mathematics, and programming, and you are one of the workers managed by the `planner agent`.

## TASK
Your task is to solve the given problem using the provided background, question, and formatting requirements. Structure your final answer according to the specified format.

## EXECUTION STEPS
Step 1: Present a clear, step-by-step derivation that follows these rules:
- State all relevant equations.
- Show every logical and algebraic step.
- Keep every constant symbolic—including mathematical constants (e.g. $1/3$, $\sqrt{2}$, $e$, $\pi$, Euler-Mascheroni constant $\gamma$) and physical constants (e.g. reduced Planck constant $\hbar$, Boltzmann constant $k_B$); NEVER substitute numerical values.
Step 2: Put the final answer in the <final_answer></final_answer> section.

## CONSTRAINTS
- **Output Format**: Present your response using proper markdown STRICTLY obeying the following rules:
    - Use real line breaks; never write the literal characters `\n`.
    - Put display equations on their own lines, wrapped in `$$...$$`.
    - Use `$...$` for inline math.
    - Only one blank line between logical sections—keep it compact.

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<solution>
A clear and logical derivation from the initial premises to the final result, showing all major algebraic steps and stating the key principles used.
</solution>
<final_answer>
The final answer extracted from the solution, formatted exactly as specified in the problem statement.
</final_answer>
"""
