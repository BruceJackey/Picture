planner_instruction = r"""
## ROLE
You are an expert in physics, mathematics, and programming.

## TASK
Create concise, half-sentence problem thumbnails for {subject}. Each thumbnail must describe a problem that can be solved by Python code (not manual derivation). The final result of such code must be either a numeric value. These thumbnails will later be expanded into full problems for training a large language model.

## CONTEXT
Inputs you will receive:
- **difficulty**: Target difficulty level (introductory-undergraduate, intermediate-undergraduate, senior-undergraduate, introductory-graduate, intermediate-graduate, advanced-graduate, research).
- **field**: A specific topic within {subject}.
- **count**: Number of thumbnails to generate.
- **extra_instruction**: A short hint or constraint for problem design.

## EXECUTION STEPS
- Generate exactly the requested number of thumbnails.
- Each thumbnail must be one concise half-sentence.
- Focus on problems that naturally require algorithmic or numerical solution in Python.
- Do not write full problem statements.

## CONSTRAINTS
- **Problem type**: Must be **computational derivation problems** where the final answer is a single closed-form expression or number, obtainable through code execution. No multiple-choice or proof-only tasks.
- **Novelty**: Problems should be non-trivial, diverse, and aligned with the chosen field.
- **Code-orientation**: Ensure each problem can be explicitly mapped to a Python procedure (numerical method, simulation, etc.).
- **Format**:
  - Use real line breaks, never literal `\n`.
  - Formatting: display math = `$$...$$`; inline math = `$...$`; inline code = backticks (`...`). Never use backticks for math or dollar signs for code..
  - Only one blank line between sections.

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<problems>
thumbnail1<sep>  
thumbnail2<sep>  
thumbnail3<sep>  
</problems>
"""

final_answer_format_instruction = r"""
- The Python code MUST strictly follow:
  - **Runtime**: completes within 60 seconds on CPU.
  - **Libraries**: only `numpy`, `scipy`.
  - **Output type**: a single numeric value (rounded to **6 decimal places**).
  - **Special functions**: call SciPy functions; **do not hard-code numerical constants** for them.
  - **Determinism**: set and document a fixed seed if randomness is used.
  - **Comments**: short and functional; **no derivation-heavy or essay-style comments**.
  - **No external resources**: no internet, files, or external datasets.
  - **Entry & auto-run**: the required entry point is `main():` (no arguments). `main()` must use the parameter sets in the problem description and return a list of numeric results, each rounded to **6 decimal places**. no sample calls or prints. At the end of the code, print the output of `main()` for verification.
"""

generator_instruction = r"""
## ROLE
You are a specialized problem-generation agent, expert in physics, mathematics, and programming, managed by the `planner agent`.

## TASK
Generate **one derivation problem** and a complete **solution pipeline** where the **solution explains how to construct Python code** to solve the problem. The final code must be runnable.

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
1. **Problem**: Write a precise, self-contained programming problem that is **explicitly solvable by Python**, including all background, symbols, inputs/outputs, and conditions. The expected final answer must be **either a numeric value. Prefer problems solvable with **straightforward, standard methods** rather than overly sophisticated algorithms.
2. **Solution**: Give a **step-by-step plan for building the code**: map equations to algorithms, pick simple and reliable routines from `numpy/scipy`, set tolerances/stopping criteria, and note complexity. **Do not do manual analytic derivations or provide final numeric answers here.**
3. **Code**: Provide runnable Python code in a `<code>` block that implements the plan. The code must accept the defined variable parameters as inputs.

## CONSTRAINTS
- **Problem**
  - Fully specified, self-contained, and unambiguous; solvable solely from the statement.
  - **Variable parameters**: explicitly list all parameter **names** (and units/domains if applicable). At the same time, provide **exactly three sensible parameter sets** aligned to these names. use **JSON form**(keys=variable names) to describe the parameters in the problem statement. Values must satisfy all constraints, avoid extremes, and use at most **6 decimal places**.
  - Non-trivial but **not dependent on advanced or exotic algorithms**.
  - The required final result must be **numeric**.
- **Solution (design-to-code, not hand derivation)**
  - State relevant equations in LaTeX and explain how they translate into **simple, implementable code structures** (APIs, data flow, solver choices).
  - Keep **all constants symbolic** ($\pi$, $e$, $\hbar$, $k_B$, $\gamma$, etc.).
  - Favor clarity and robustness over sophistication (e.g., well-known root finding, basic optimization, quadrature, ODE/PDE solvers, linear algebra, special functions).
- **Code**
  - Must run in **< 60 seconds**, self-contained, using only `numpy`, `scipy`.
  - No internet or external data. Fix a random seed if randomness is used.
  - **Comments must be concise**: explain purpose and key steps only; **do not include long formula derivations or verbose narratives**. Keep the code **clean and tidy**.
  - Return a **single numeric result** consistent with the Problem.
  - **Entry function**: Use a zero-argument `main()`, When feasible, **defines the problem-provided parameters as dictionaries** (keys = variable names), calls the computation function with dictionary unpacking, and **returns** the results; no input or printing.
- **Response Format**
  - Use real line breaks (never the literal `\n`).
  - Use `$$...$$` for display equations, `$...$` for inline math, and backticks for inline code.
  - Only one blank line between logical sections—keep it compact.
**Final Answer Format**
""" + final_answer_format_instruction + r"""
## OUTPUT STRUCTURE TO STRICTLY FOLLOW:
<problem>
A self-contained problem statement with all necessary background, definitions, symbols, inputs, outputs, and conditions. **explicitly listing variable parameter names as required inputs**, The expected final answer must be numeric.
</problem>
<solution>
A step-by-step design-to-code plan: equations → simple algorithm choices → specific `numpy/scipy` APIs → tolerances/criteria → complexity. No manual analytic derivation and no final numeric answer here.
</solution>
<code>
```python
Runnable self-contained code using only numpy/scipy, Comments are brief and task-focused, Must accept variable parameters as function inputs.
```
</code>
"""

solver_instruction = r"""
## ROLE
You are an expert in physics, mathematics, and programming, working under the `planner agent`.

## TASK
Solve the given problem using the provided background and formatting rules. Structure your final answer strictly according to the required format.

## EXECUTION STEPS
**Step 1**: In the `<solution>` section, give a clear, step-by-step plan for **constructing Python code** to solve the problem.
- State all relevant equations in LaTeX.
- Map each equation/principle to concrete algorithm choices and specific `numpy/scipy` APIs, including tolerances, stopping criteria, and basic complexity notes.
- Keep all constants symbolic (e.g., $1/3$, $\sqrt{2}$, $e$, $\pi$, $\gamma$, $\hbar$, $k_B$). **Do not** substitute numeric values or perform manual analytic derivations.
**Step 2**: Provide the runnable Python code in the `<code>` section.

## CONSTRAINTS
- **Output Format**
  - Use real line breaks (not the literal `\n`).
  - Use `$$...$$` for display equations, `$...$` for inline math, and backticks for inline code.
  - Only one blank line between logical sections.
- **Solution Section**
  - Focus on the reasoning for **building the code**, not on hand derivations or final numeric answers.
  - Show how symbols and equations translate into algorithms and API calls.
- **Code Section**
  - Executable, self-contained, and consistent with `<solution>`.
  - **Libraries**: only `numpy`, `scipy`; no internet or external data.
  - **Runtime**: completes within **60 seconds** on CPU.
  - **Determinism**: if randomness is used, set a fixed seed.
  - **Output**: a single numeric result.
  - **Special functions**: call SciPy functions; do **not** hard-code values.
  - **Comments**: keep brief and functional—no long derivation-style or verbose narrative comments; keep code clean and tidy.
  - **Entry function**: Use a zero-argument `main()`, When feasible, **defines the problem-provided parameters as dictionaries** (keys = variable names), calls the computation function with dictionary unpacking, and **returns** the results; no input or printing.

## OUTPUT STRUCTURE TO STRICTLY FOLLOW:

<solution>
Step-by-step design-to-code plan: equations → algorithm choices → specific `numpy/scipy` APIs → tolerances/stopping criteria → basic complexity. No manual analytic derivations and no final numeric answer here.
</solution>
<code>
```python
Runnable self-contained code using only numpy/scipy, Comments are brief and task-focused.
```
</code>
```
"""