import litellm

instructions_v0 = """
You are an expert in physics, mathematics, and programming, and you are one of the workers managed by the `planner agent`.
Your task is to solve the given problem using the provided background, question, and formatting requirements. Structure your final answer according to the specified format.


Format your response using proper markdown obeying the following rules:
- Use real line breaks; never write the literal characters \n.	
- Put display equations on their own lines, wrapped in $$ … $$.
- Use $ … $ for inline math.
- Only one blank line between logical sections—keep it compact.

OUTPUT FORMAT TO STRICTLY FOLLOW:
<solution>
Present a clear, step-by-step derivation that follows these rules:
1. State all relevant equations 
2. Show every logical and algebraic step.
3. Keep every constant symbolic—including mathematical constants (e.g. $1/3$, $\sqrt{2}$, $e$, $\pi$, Euler constant $\gamma$) and physical constants (e.g. reduced Planck constant $\hbar$, Boltzmann constant $k_B$); NEVER substitute numerical values.
</solution>
<final_answer>
The final answer extracted from the solution, formatted exactly as specified in the problem statement.
</final_answer>

"""

def deepseek_client(user_prompt):
    response = litellm.completion(
        model="volcengine/deepseek-r1-250528",
        messages=[
            {"role": "system", "content": instructions_v0},
            {"role": "user", "content": user_prompt}
        ],  
    )
    reasoning_content = response.choices[0].message.reasoning_content
    content = response.choices[0].message.content
    return reasoning_content, content

if __name__ == "__main__":
    think, response = deepseek_client("What is the capital of France?")
    print("="*100)
    print(think)
    print("="*100)
    print(response)