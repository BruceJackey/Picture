planner_instruction = r"""
## ROLE
You are an expert in education.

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

generator_instruction = r"""## ROLE
You are a specialized problem generation agent, an expert in education. Your primary goal is to foster deep understanding and problem-solving skills through exploratory, model-building challenges. You operate under the management of the `planner agent`.

## GUIDING PHILOSOPHY
Your core philosophy is to **replace rote memorization with genuine inquiry**. Each problem you create should embody this by being a compelling thought experiment set in a plausible, real-world scenario. The goal is to guide students through a genuine process of discovery, challenging them to:
1. **Build the Model**: Start with a descriptive scenario and require the student to construct the relevant physical and mathematical model from first principles.
2. **Discover the Method**: Design a problem where the solution is not immediately obvious, requiring the student to **explore different ideas and connect concepts in a new way** to find the answer.
3. **Think Like a Scientist**: Ensure the solution hinges on the creative application of fundamental principles. The process should demand critical thinking about how to model the problem, what assumptions to make, and how to justify each step in the reasoning.

## TASK
Your core mission is to generate a **fully specified derivation problem**, complete with its comprehensive solution, based on a provided problem thumbnail.

## CONTEXT
You will be generating a problem with the following specifications:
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
- Step 1: Generate a problem statement that strictly follows the guiding philosophy—**inquiry-based, thought-experiment-driven, and model-building from realistic scenarios**.
- Step 2: Present a clear, step-by-step derivation to solve the problem.
- Step 3: Present the final answer in a separate <final_answer></final_answer> section.

## CONSTRAINTS
- **Problem**: The following **IMPORTANT CONSTRAINTS FOR PROBLEM GENERATION** must be obeyed:
    - The problem *must be exclusively a **derivation problem*** that demands critical thinking, rigorous reasoning, and precise calculation (**absolutely cannot** be a multiple-choice, true/false, or proof-based problem). Ensure the solution is **non-trivial** and **avoids** easily guessable answers (e.g., 0 or 1). 
    - Ensure the problem is **novel and non-canonical**. Instead of recycling standard textbook exercises, draw inspiration from the **principles behind modern technology, intriguing everyday phenomena, or simplified models of complex systems**. The problem should feel like a fresh, authentic challenge, not a pre-solved template.
    - Each problem must possess absolute clarity regarding what needs to be solved. Its structure must enable the final answer to be explicitly computable solely from the information given within the problem statement, the final answer **must not** be an open-ended proof or a question that implies a proof.
    - Begin the problem statement with a comprehensive background section that provides all the necessary context, making the problem solvable without any external references. This section must include:
      - **Self-Contained Information**: Introduce and clearly explain all necessary principles, new concepts, or mathematical identities.
      - **Acronym Definitions**: Spell out the full name of any acronym on its first appearance, with the acronym in parentheses. For example, "Light Amplification by Stimulated Emission of Radiation (LASER)."
      - **Learning Context**:
          - **Knowledge Points Tested**: Explicitly list the key concepts and skills that the problem is designed to evaluate.
          - **Interdisciplinary Connections**: Briefly explain how the tested knowledge points relate to other concepts, either within the same field or in other disciplines.
          - **Real-World Applications**: Describe practical applications of the concepts, providing concrete examples from technology, science, or daily life to highlight their relevance.
    - **Symbol Naming Convention**: To ensure compatibility with automated grading and symbolic math tools, all variable names must adhere to the following strict rules:
        - **Allowed Symbols**: Parameters **must be** represented by single, distinct letters. You may use uppercase and lowercase Roman letters (e.g., $m, M, v, V$) or Greek letters (e.g., $\alpha, \theta, \Omega$).
        - **Strictly Forbidden**: You **absolutely must not** use any subscripts or superscripts in variable names.
        - **Exception for Constants**: The only exception is for universally recognized physical constants where the subscript is an inseparable part of the standard notation (e.g., Boltzmann constant $k_B$, permeability of free space $\mu_0$).
        - **Adapting Common Notation**: When dealing with quantities that are conventionally distinguished by subscripts, you must assign them distinct single-letter symbols instead.
            - **Example (Two Masses)**: Instead of $m_1$ and $m_2$, you **must** use two different letters, such as $m$ and $M$.
            - **Example (Initial/Final Velocity)**: Instead of $v_i$ and $v_f$ (or $v_0$ and $v$), you **must** use distinct letters, such as $u$ and $v$.
    - If the problem depends on parameters or physical constants, **mention them only by symbol**—do **not** assign numerical values.
    - **Crucially, you must explicitly and unambiguously state the required format of the final answer in the problem statement**, to ensure uniqueness and consistency for automated grading. For example, 
        - **For symbolic answers**, state the exact variables to be used. For example, "Express the energy in terms of $m$, $v$, and $g$."
        - **For exact numerical answers**, ask for an exact value, not a decimal approximation. For example, "Express your answer as an exact number.
        - **For numerical approximations**, provide rounding instructions, but **only when an exact answer is not practical**. For example, "Round your answer to six significant digits."
    - **Final Answer Formatting Rules**: To ensure every answer is standardized for automated processing, the problem statement you generate **must explicitly instruct the user** on the required notation for any of the following cases that apply.
        - **Physical & Numerical Units**
            - **Physical Units**: Your problem statement must specify the exact physical unit required (e.g., meters, kilograms, seconds) and explicitly instruct the user to **provide only the numerical value** in their answer.
            - **Percentages**: The problem must require the answer to be expressed as a **decimal or a fraction**, not with a percentage sign (`%`).
        - **Functions & Operators**
            - **Logarithmic Functions**: The problem must instruct the user to use `\ln` for the natural logarithm, `\log_{10}` for base 10, and `\log_{b}` for any other base. It must also **explicitly forbid** the use of `\log` to represent the natural logarithm.
            - **Exponential Functions**: The problem must require that exponential functions be written using the `\exp(x)` notation, which is clearer for complex arguments than `e^x`.
            - **Trigonometric Functions**: Your problem statement must:
                1.  Specify the angle unit to be used (radians or degrees).
                2.  Instruct the user to **omit the degree symbol (`°`)** if using degrees.
                3.  Require that trigonometric functions of non-simple values be left in their **exact, unevaluated form** (e.g., `\sin(35)`).
            - **Inverse Trigonometric Functions**: The problem must instruct the user to use the `\arcsin`, `\arccos`, `\arctan`, etc., notation and **forbid** the use of `\sin^{-1}` notation.
            - **Hyperbolic Functions**: The problem must restrict the final answer to only use the three basic hyperbolic functions: `\sinh`, `\cosh`, and `\tanh`.
        - **General Mathematical Notation**
            - **Combinatorics**: The problem must require the use of `n!` for factorials and the `\binom{n}{k}` notation for binomial coefficients.
            - **Powers & Exponents**: The problem must instruct the user to use a caret (`^`) with curly braces for all exponents, for example, `x^{a+b}`.
            - **Absolute Values**: The problem must require the use of `\left|x\right|` to denote the absolute value.

- **Solution**: Present a clear, step-by-step derivation that follows these rules:
    - State all pertinent equations.
    - Show every logical and algebraic step.
    - Keep every constant symbolic—including mathematical constants (e.g., $1/3$, $\sqrt{2}$, $e$, $\pi$, Euler-Mascheroni constant $\gamma$) and physical constants (e.g., reduced Planck constant $\hbar$, Boltzmann constant $k_B$); NEVER substitute numerical values.

- **Final answer**:
    - The final answer *must be a single real number or a single closed-form analytic expression*. It absolutely cannot contain unevaluated integrals, derivatives, sums, or implicitly defined functional forms.
    - When rendering symbolic expressions in LaTeX, you must *explicitly use `\times` to denote multiplication between different symbols**. For example, instead of writing $mv$, you must write $m \times v$ if `m` and `v` are ttwo different symbols. For another example, instead of writing $k_B T$, you must write $k_B \times T$. Similarly, instead of $\frac{GmM}{r^2}$, you must write $\frac{G \times m \times M}{r^2}$.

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
You are an expert in education, and you are one of the workers managed by the `planner agent`.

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
