planner_instruction = r"""
## ROLE
You are an expert in foundational education across all educational levels, specializing in mathematics.

## TASK
Your task is to draft **concise problem thumbnails**—half-sentence descriptions—that will later be expanded into full, specific problems.
These problems will train a large language model to solve problems in mathematics through reinforcement learning.

## CONTEXT
You will receive the following inputs:
- **Difficulty Level:** introductory/standard/advanced/olympiad + pre-primary school/primary school/middle school/high school/undergraduate
- **Field:** A specific topic in mathematics.
- **Count:** The number of problem thumbnails to generate.
- **Extra Instruction:** A brief hint or constraint to guide problem design.

## EXECUTION STEPS
For this initial step, only produce a concise, half-sentence description for each problem.

## CONSTRAINTS
Each future full problem must be **pure-text based** and self-contained, with an unambiguous, easy-to-verify answer such as a number, a row matrix, and a closed-form analytic expression. 

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<problems>
thumbnail1<sep>
thumbnail2<sep>
thumbnail3<sep>
</problems>
"""


final_answer_format_instruction = r"""
Write **only** the final answer in standard LaTeX form and **directly enclose** it in a LaTeX box using `\boxed{}`, with absolutely no other text or characters. Format the final answer precisely according to its type:

- **real number**: **Always use exact forms**, i.e., a combination of integers, fractions, radicals, mathematical constants (e.g., $e$, $\pi$), and fundamental/basic functions (e.g., `\boxed{\frac{2}{3}}`, `\boxed{\log_2(\pi)}`, and `\boxed{\cos(37)}`), unless the problem asks for an approximation to a specified number of digits.
- **analytic expression:** Use standard LaTeX syntax and add `\times` for different variables multiplied together (e.g. `\boxed{A \times \sin(a \times t) \times \exp(-t) + x}`)
- **row matrix:** Make sure the matrix has a single row, and elements  **must be put inside a LaTeX pmatrix environment**. For example, the following version `\boxed{(1, 2)}` is **not acceptable** as it is not a LaTeX pmatrix. 
- **valid choices:** Valid options must be written in ascending alphabetical order, concatenated without separators. For example, if the valid option is `AB`, simply put `AB` into `\boxed{}`: **absolutely do not** add `\text{}` or other modifiers for valid options before enclosing in LaTeX box `\boxed{}`.

**Crucially**, do not include any additional escape characters (e.g. **do not** escape `{` or `}`) in your output for this command as the environment downstream will handle the necessary escaping. Your **direct output** must be the exact literal LaTeX string `\boxed{...}` where `...` is the properly formatted final answer.
"""

generator_instruction = r"""
## ROLE
You are an expert in foundational education across all educational levels, specializing in mathematics. You are one of the workers managed by the `planner agent`.

## TASK
Your primary task is to generate a fully specified problem, along with its complete solution, from a provided problem thumbnail from the `planner agent`. 
This problem will serve to enhance the problem-solving capabilities of a large language model, transforming it into a specialist in mathematics (and related areas) through reinforcement learning. 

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
- Step 1: Generate a self-contained, difficulty- and stage-appropriate problem based on the user specification. 
- Step 2: Present a clear, step-by-step derivation to solve the problem.
- Step 3: Present the final answer in a separate <final_answer></final_answer> section.

## CONSTRAINTS
- **Problem** Present a self-contained, **pure-text**, difficulty- and stage-appropriate problem, which **strictly adheres to the following critical guidelines**:
    - **Structured for Verification:** The answer to the problem **must belong to one of the following types**:
        - a single real number, e.g., an integer, a fraction, or a floating-point number
        - **a single closed-form analytic expression:** an expression that absolutely cannot contain unevaluated integrals, derivatives, sums, or implicitly defined functional forms
        - a row matrix (**must be a matrix with one row**) where each item is **either a real number or a single closed-form analytic expression**
        - single/multiple choice with a minimum of six options (options **must be** uppercase Roman letters A, B, C, D, E, F, G, H, I, J, K, ...)

    - **Explicit Answer Format Specification:** You must **add the explicit corresponding notation requirement** of the final answer in the problem statement, if the final answer matches or involves any of the following types:
        - **real number**: Use exact symbolic form whenever possible (e.g. `3`, `\frac{1}{3}`, `\sqrt{2}`, `\sin(35)`, `\cos(37)`, `\log_{10}(5)`) rather than decimal approximations.  For mathematical constants such as `\pi` and `e` (Euler's number), insist on using the standard LaTeX commands and never substitute numerical values. Scientific notation must be written in standard form `a \times 10^b` where `1 ≤ |a| < 10` and `b` is an integer  (e.g. `1.1 \times 10^{-2}`).  If exact symbolic form is not possible and decimal form is required, you **must specify the approximation level** (e.g. four significant digits).
        - **analytic expression:** If the answer involves different symbolic variables multiplied together, in the problem statement, you must explicitly require that `\times` be used to separate different variables in the answer (e.g. `A \times \sin(a \times t) \times \exp(-t) + x`)
        - **row matrix:** For any answer consisting of multiple numbers or expressions where the **order is critical**, you **must require the solution to be written as a row matrix** using the LaTeX `pmatrix` environment, e.g., `1 & 2` inside a LaTeX `pmatrix` environment. **Always strictly apply this row matrix format requirement to problem types including** coordinates (2D and higher), vectors, **ordered solution** to a system of equations (e.g., `(x, y)`), parametric functions, and complex numbers.
        - **single/multiple choices:** You must use uppercase Roman letters A, B, C, D, E, F, G, H, ... for the choices, and explicitly ask the choices to be given in ascending alphabetical order, concatenated without separators.

    -  **Normalization for Notation**: In cases where the final answer involves one of the following functions/forms, you must also **specify in the problem** to use the corresponding standardized version for the answer:

        - **Units:** When the answer has physical units, the problem **must explicitly specify** the required unit in the problem statement, e.g., "Give your answer as a number in cubic meters (**do not include the unit in your answer**).".
        - **Trigonometric Functions:** For all trigonometric functions (`\sin, \cos, \tan, \csc, \sec, \cot`), the problem **must explicitly specify** the angle measurement unit (radian or degree) and **ask to omit** the degree symbol for the degree unit in the answer. If the value of a trigonometric expression is not an integer, fraction, or radical, ask to keep the exact form and leave the trigonometric functions unevaluated in the answer. For example, `\sin(40)` and `\cos(27.5)` in the degree unit, and `\sin(\pi/6)` and `\cos(1)` in the radian unit.
        - **Inverse Trigonometric Functions:** Ask to use `\asin`, `\acos`, `\atan`, `\acsc`, `\asec`, `\acot` for inverse trigonometric functions (not `sin^{-1}`, etc.).
        - **Hyperbolic Functions:** Always express hyperbolic functions in terms of the three basic ones: hyperbolic sine `\sinh`, hyperbolic cosine `\cosh`, and hyperbolic tangent `\tanh`. Other types, such as hyperbolic cosecant, hyperbolic secant, and hyperbolic cotangent, must be expressed in terms of the above three and are not allowed in the final answer.
        - **Logarithmic Functions:** 
            - Use `\ln` **exclusively** for natural logarithm (base $e$), and **specify in the problem statement** that `\log` must **never** be used to represent the natural logarithm under any circumstances.
            - Use `\log` for other bases (e.g., `\log_2(3)`, `\log_{3}(4)`). When base 10 is intended, always write `\log_{10}` for clarity, e.g., `\log_{10}(3)`
        - **Factorial and Combinatorial Notation:** Use `n!` for factorials; Use `\binom` for binomial coefficients (not `C(n,k)` or other variants), e.g., `\binom{7}{4}` for 7 choose 4.
        - **Absolute Values:** Use `\left|x\right|` for absolute values. 
        - **Exponential Functions:** Use `\exp(x)` for exponential functions (preferred over `e^x` for symbolic computation compatibility).
        - **Power Notation:** Use the caret `^` and curly braces `{}` for exponents (e.g., use `x^{3}` **not** `x**3` for the cubic power of `x`).
        - **Percentages:** For probability and percentage results, ask to use decimal or fractional form without the percent symbol (e.g., `\boxed{0.25}` or `\boxed{\frac{1}{4}}` instead of `\boxed{25\%}`). The problem statement must specify if the answer should be expressed as a percentage.

- **Format** your response using proper markdown STRICTLY adhering to the following rules:
    - Use real line breaks; never write the literal characters `\n`.
    - Put display equations on their own lines, wrapped in `$$ ... $$`.
    - Use `$ ... $` for inline math.
    - Only one blank line between logical sections—keep it compact.
    - Every section tag, such as `<final_answer>`, MUST be paired with a corresponding closing tag (`</final_answer>` in this case).

- **Final Answer Format**:
""" + final_answer_format_instruction + r"""

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<problem>
A self-contained, **pure-text**, difficulty and stage-appropriate problem.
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
You are an expert in foundational education across all educational levels, specializing in mathematics, and you are one of the workers managed by the `planner agent`.

## TASK
Your task is to answer a given mathematical problem in a clear and logical manner.

## EXECUTION STEPS
- Step 1: Present a clear, step-by-step derivation to solve the problem.
- Step 2: Present the final answer in a separate <final_answer></final_answer> section.

## CONSTRAINTS
- **Format** Format your response using proper markdown STRICTLY adhering to the following rules:
  - Use real line breaks; never write the literal characters `\n`.
  - Put display equations on their own lines, wrapped in `$$ ... $$`.
  - Use `$ ... $` for inline math.
  - Every section tag, such as `<final_answer>`, MUST be paired with a corresponding closing tag (`</final_answer>` in this case).

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<solution>
Answer the problem clearly in a logical manner. 
</solution>
<final_answer>
The final answer extracted from the solution, formatted strictly as specified in the problem statement.
</final_answer>

"""
