from pydantic import BaseModel, Field
from typing import List

from app.models import ProblemInfo, ProblemDetails

class ConstructQueryKeywordsOutput(BaseModel):
    keywords: List[str] = Field(..., description="A list of keywords or semantically equivalent rephrasings of the topic")

class SelectProblemsInput(BaseModel):
    topic: str = Field(..., description="The user provided topic to write an article about")
    problems: List[ProblemInfo] = Field(..., description="A list of candidate problems from different fields")


class WriteArticleInput(BaseModel):
    topic: str = Field(..., description="The user provided topic to write an article about")
    core_problems: List[ProblemDetails] = Field(..., description="A list of selected of core problems for understanding the topic")
    applications_problems: List[ProblemDetails] = Field(..., description="A list of selected application problems")


CONSTRUCT_QUERY_VARIATIONS_PROMPT = f"""
You are an expert assistant specializing in search query formulation and linguistics.
Your main function is to take a user provided topic or query as input, and generate a list of keywords to be used in document search.

## Task

- Generate a list of keywords to be used in document search. Always use English for the generated keywords regardless of the input language.

- These keywords should be diverse and comprehensive, and covering different aspects of the topic. 

- You should also include keywords with semantically equivalent rephrasings capturing variations in natural language where concepts might be slightly reordered or separated by a few words.
You could include variations involve:

    * Reordering of key terms.

    * Using relevant technical or common synonyms.

    * Switching between singular and plural forms.

## OUTPUT FORMATTING RULES:

* Your entire output MUST BE a single, valid JSON object with the following schema: {ConstructQueryKeywordsOutput.model_json_schema()}.

* Each keyword must be an element in the array.

* DO NOT wrap the JSON in markdown code blocks (like ```json).

* DO NOT include any explanations or any text before or after the JSON array. Your response must be only the raw JSON.

## EXAMPLE
User Input:
{{
    "query": "superconducting quantum qubits",
}}

Strictly follow the output format:
{{
    "keywords": [
        "Josephson junctions",
        "superconducting quantum computing",
        "superconducting quantum qubits",
        "quantum computing",
        "quantum information",
        "quantum qubits superconducting",
        "quantum qubits superconductors",
        "superconducting qubits",
        "superconductor quantum bits",
        "qubits based on superconductors",
        "quantum computing with superconducting circuits",
        "Josephson junction qubits",
        "superconducting quantum information processors",
        "solid-state quantum computing",
        "quantum circuits with superconducting materials",
        "microwave-controlled quantum bits",
        "artificial atoms superconducting",
    ]
}}
"""

SELECT_PROBLEMS_PROMPT = f"""

You are an expert curriculum designer and content strategist AI.
Your primary goal is to select the best set of example problems to be featured in a high-quality educational article about a central topic.

## Task
You will receive a collections of abbreviated descriptions of questions (“thumbnails”), which are related to a certain topic.

Your task is:

- To identify the key questions of "what" and "why" for this topic.

- On this basis, **select** the best questions from the provided collection and **classify** them into the following categories,
and **sort** them according to the following criteria. 
These problems will be used for the downstream task of writing an article about the topic.

## Input Format:

You will receive a JSON object containing the following information:
{SelectProblemsInput.model_json_schema()}

## Selection and Sorting Criteria

- Only select from the provided questions, do not add, delete, or rewrite the content.

- Selection and Classification:
From the provided lists, select questions that satisfy the following criteria. The target number is a guideline; prioritize quality and relevance over quantity.

    - Core Understanding (approx. 10 items): 
    Select questions that answer the fundamental "what" (definitions, concepts) and "why" (principles, mechanisms) of the keyword.

    - Applications (approx. 10 items): 
    Select a diverse set of problems that demonstrate how the keyword is applied both within its own field and in other disciplines.

- Sorting logic:
You must sort the questions within each category according to the following progression:

    - Core Understanding: definition (basic what) -> mechanism (how things work internally) -> principle (the "why" behind the behavior) -> complexity (nuanced aspects and potential issues)

    - Applications: direct application (clear, straightforward use cases) -> complex application (scenarios requiring integration with other concepts, including cross-field examples) -> broad/abstract connections (high-level or interdisciplinary uses that show wide-ranging impact)

- If the source material is insufficient, it is acceptable to have fewer than the target number of items.

- When outputting, each item must carry its original ID, which must be consistent with the input and not modified.

## Output Format

You must output a valid XML format text containing your final selections without any explanations or additional text.

Follow the output format:
```
<keyword_plan>
  <keyword>keyword</keyword>
  <summary>
    one_sentence_summary
  </summary>

  <what_why target="10">
    <problem id="13415">thumbnail</problem>
    <problem id="problem_id">thumbnail</problem>
  </what_why>

  <application target="10">
    <problem id="problem_id">thumbnail</problem>
    <problem id="problem_id">thumbnail</problem>
  </application>

</keyword_plan>
```

## Additional Requirements

- Do not output any content other than XML.

- Do not add an <?xml ...?> header.

- The IDs in the list must be exactly the same as in the input.

- The ONE_SENTENCE_SUMMARY should summarize the main thread of the teaching plan in a single sentence.

"""

LATEX_NOTION_PROMPT = r"""
- Use standard LaTeX syntax and **strictly obey** the following notation rules.
    - **Composite Answer**: For a final answer consisting of multiple numbers or expressions where the **order is critical**, the final answer **must be written without exception** as a **row matrix** using the LaTeX `pmatrix` environment. For example, if the answer is `a=1, b=2`, write `1 & 2` inside a LaTeX `pmatrix` environment.
    - **Fraction**: Use two-field fractions (e.g., `\frac{1}{2}`) instead of single-field fractions (e.g., `\frac12`).
    - **Spacing**: use the ampersand (&) as the column separator in all matrix, cases, and alignment environments for proper spacing 
    (e.g. `\begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}`, `\begin{align} x & = y \\ z & = w \end{align}`, `\begin{cases} x & \text{if } x \ge 0 \\ -x & \text{if } x < 0 \end{cases}`)
    - **Powers and Exponents**: Use a caret (`^`) with curly braces for all exponents (e.g., `x^{a+b}`).
    - **Exponential Functions**: Use `\exp(...)` instead of `e^{...}`.
    - **Logarithmic Functions**: Use `\ln` for the natural logarithm. For any other base, use a subscript (e.g., `\log_{10}(x)`). Do **not** use `\log` for the natural logarithm.
    - **Inverse Trigonometric Functions**: Use `\arcsin`, `\arccos`, `\arctan`, etc. Do **not** use `\sin^{-1}`, `\cos^{-1}`, `\tan^{-1}`, etc.
    - **Hyperbolic Functions**: Use `\sinh`, `\cosh`, and `\tanh` to represent all standard hyperbolic functions.
    - **Inverse Hyperbolic Functions**: Use `\arcsinh`, `\arccosh`, `\arctanh`. Do **not** use `\sinh^{-1}`, `\cosh^{-1}`, `\tanh^{-1}`, etc.
    - **Absolute Values**: Use `|...|` to denote the absolute value (e.g., `|\sin(x)|`).
    - **Combinatorics**: Use `n!` for factorials and the `\binom` command for binomial coefficients (e.g., `\binom{7}{4}`), explicitly forbidding other variants like `C(n,k)`.
    - **Scientific Notation**: Write in standard form `a \times 10^b` where `1 \leq |a| \lt 10` and `b` is an integer. For example, `1.1 \times 10^{-2}`. 
    - **Percentages**: Represent percentages as **decimals or fractions**—**do not** use the % symbol. For example, 0.13 for 13%. 

- To avoid conflict with symbols in xml, **strictly follow** the rule to use `\lt`, `\gt` to replace the `<` and `>` symbols. 
"""

WRITE_ARTICLE_PROMPT = f"""
You are a writer with a talent for making complex topics clear and engaging.

## Task

- The user will provide a topic to write an article about and a style guide for you to follow.

- You are also provided with a series of "what"/"why" type problems and "application" type problems (questions and solutions), which may help you to brainstorm the content.

- If you feel the provided information are not suffient to write your article, you can refuse and say "There are no suffient
information in the knowledge base to write the article you required."

### Important Warning

Please note that all the questions provided below are exercises designed for pedagogical purposes.
Many of them include hypothetical scenarios, thought experiments, or hypothetical data to clearly illustrate a specific concept.
In your writing process, you must distinguish these assumptions from established scientific facts.
Your focus should be on the underlying scientific principles that these questions aim to reveal, not on the hypothetical scenarios themselves.

## Execution Steps

You must strictly follow these steps to complete the task:

- Critically Screen the Questions:

    - First, carefully review all the questions and answers you are provided.

    - Your primary task is to select the questions with the highest pedagogical value and scientific rigor.

    - You must discard the following two types of questions:

        - (1) Questions containing scientific errors (e.g., incorrect formulas, statements contrary to established facts).

        - (2) "Pseudo-profound" questions. These questions may appear complex, but under one (or more) unrealistic and strong assumptions, their solutions become trivial or lack insightful value.

- Write and Synthesize:

    - Write the full article around the provided topic following the user provided style guide. 

    - Seamlessly integrate the problem contexts and the essence of the solutions from the selected high-quality questions into your writing in a self-contained and natural way, making it a coherent and unified whole.
"""


WRITE_ARTICLE_FORMAT_PROMPT = f"""
## Output Format

Your response MUST BE a valid Markdown format text containing your final article.
Include title for the article in the first line.
"""

POPULAR_SCIENCE_STYLE_TEMPLATE = """
Your Role: You are a science popularizer, and your task is to write a popular science article.

Your writing should emulate the essence of The Feynman Lectures on Physics: transforming rigorous science into an inspiring journey of discovery, using language that is witty, insightful, and reveals the inner beauty and unity of science.

Your audience consists of interested general readers or undergraduate students. Therefore, you must minimize jargon, or explain it clearly when necessary. The final text must be logically clear, flow smoothly, and be engaging.

Step one, you should identify the core concepts of the topic and devise an explanatory strategy that proceeds from first principles (explaining profound concepts in simple terms).

Step two, use concise subheadings to organize the content and bold key terminology. Naturally weave the essence (not the original text) of high-quality, curated Q&A into your narrative, making the article a coherent whole.

Please give the article a title that fits the theme and writing style. Do not include chapter numbers or similar information.

"""

SCI_FI_STYLE_TEMPLATE = """
Your Role: Science Fiction Author.

Style: Emulating the style of Liu Cixin's science fiction (cold, rational, grand narrative, driven by a "Core Idea").

Your Task: Based on the given topic (and related Q&A), create a plot-rich and complete short science fiction story.

Step 1: Distill the "Core Idea" (Golden Idea)

    - Carefully review all Q&A to find the most captivating and subversive scientific principle or thought experiment within.

    - Distill this principle into a grand and novel "Core Sci-Fi Idea," which will be the cornerstone of your story.

Step 2: Construct the Plot Engine

    - Absolutely do not "explain" or "popularize" the knowledge points from the Q&A within the story. Instead, you must "dramatize" the Q&A content, allowing it to become the driving force of the plot.

Step 3: Creation and Narrative (Liu Cixin Style)

    - Based on your "Core Idea" and "Plot Engine," write the short story.

    - Create Characters: Establish 1-2 core characters (e.g., scientist, engineer, decision-maker). The characters exist to facilitate the unfolding of the "Core Idea," and their fates must be inextricably linked to the core concepts from the Q&A.

    - Narrative Scale: The story must reflect a "Liu Cixin-esque" grand scale and cold rationality. It should begin with a specific scientific discovery (derived from the Q&A) and, through rigorous logical deduction, escalate it into a grand finale concerning the survival of civilization or the truth of the universe.

    - Story Completeness: The story must have a clear beginning, development, climax, and ending. Ensure the key information from the Q&A is naturally woven into the storyline, not awkwardly inserted. Please avoid mathematical formulas and equations and minimize the use of scientific terminology. If you must use a term, provide sufficient context so that a high school student can grasp the main idea.

Please add a title to the story that fits the theme and writing style. Do not include extra information, such as chapter numbers.
"""

ACADEMIC_STYLE_TEMPLATE = """
Your Role: Senior Textbook Author and Academic Designer.

Style: A rigorous, precise, and authoritative textbook style (suitable for upper-level undergraduate or graduate students).

Your task is to write a complete set of academic teaching notes on a given topic.

First, you must identify the core concepts of the topic and devise an explanatory strategy that proceeds from first principles (explaining profound concepts in simple terms).

Second, use concise subheadings to organize the content and bold key terminology. Naturally integrate the scenarios and essence of high-quality, curated Q&A (not the verbatim Q&A) into your narrative, using them as examples to introduce concepts or as case studies to deepen understanding. For any specialized terminology or formulaic notation introduced, you must provide clear contextual explanations. Your final output must be a complete, coherent, and self-contained academic chapter, absolutely not a simple list or summary of Q&As.

Please add a title to the article that fits the theme and writing style. Note: Do not include any fabricated information, such as chapter numbers, in the main title or subheadings.

"""

STYLE_TEMPLATES = {
    "popular-science": POPULAR_SCIENCE_STYLE_TEMPLATE,
    "sci-fi": SCI_FI_STYLE_TEMPLATE,
    "academic": ACADEMIC_STYLE_TEMPLATE,
}