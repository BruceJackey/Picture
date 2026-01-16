from pydantic import BaseModel, Field
from typing import List, Dict, Optional
from article_writer.agents.schema import ProblemInfo, ProblemDetails
from article_writer.agents.prompts.feynman_prompt import feynman_core_concepts_prompt, feynman_applications_prompt
from article_writer.agents.prompts.hardcore_science import hardcore_core_concepts_prompt, hardcore_applications_prompt
from article_writer.agents.prompts.science_fiction_prompt import science_fiction_prompt

class ConstructQueryVariationsInput(BaseModel):
    queries: List[str] = Field(..., description="A list of original queries")

class Variations(BaseModel):
    original_query: str = Field(..., description="The original query")
    variations: List[str] = Field(..., description="A list of semantically equivalent rephrasings")

class ConstructQueryVariationsOutput(BaseModel):
    query_variations: List[Variations] = Field(..., description="A list of query variations")

class SelectProblemsInput(BaseModel):
    field_name: str = Field(..., description="The broader academic field")
    topic_name: str = Field(..., description="The specific topic for the article")
    education_level: str = Field(..., description="The intended audience level")
    topic_problems: List[ProblemInfo] = Field(..., description="A list of candidate problems under the topic")
    cross_field_problems: List[ProblemInfo] = Field(..., description="A list of candidate problems from different fields")

class KeywordSelectProblemsInput(BaseModel):
    keyword: str = Field(..., description="The keyword")
    problems: List[ProblemInfo] = Field(..., description="A list of candidate problems")


class ToolSelectProblemsInput(BaseModel):
    tool_name: str = Field(..., description="The name of the tool")
    one_line_profile: str = Field(..., description="One-line profile of the tool")
    problems: List[ProblemInfo] = Field(..., description="A list of candidate problems")


def tool_select_problems_prompt() -> str:
    return f"""
You are an expert at selecting the most relevant scientific problems that demonstrate where and how a computational/scientific tool can be applied.

## Task
You will receive a tool's name and profile, along with a collection of candidate problems retrieved from a scientific problem database.

Your task is to select exactly 5 problems that are most relevant to the tool. These problems should demonstrate:
1. The types of scientific questions/challenges the tool helps address
2. The fields and topics where the tool is applicable
3. Practical use cases for the tool

## Input Format:

You will receive a JSON object containing the following information:
{ToolSelectProblemsInput.model_json_schema()}

## Selection Criteria

- Select exactly 5 problems (or fewer if fewer than 5 are provided)
- Prioritize problems that are directly relevant to the tool's purpose and functionality
- Prefer problems that demonstrate diverse applications (different fields/topics) if possible
- Avoid problems that are only tangentially related
- Only select from the provided problems, do not add, delete, or modify problem IDs or content

## Output Format

You must output a valid XML format text containing your final selections without any explanations or additional text.

Follow the output format:
```
<tool_problems>
  <tool_name>tool_name</tool_name>
  <selected_problems>
    <problem id="problem_id">thumbnail</problem>
    <problem id="problem_id">thumbnail</problem>
    <problem id="problem_id">thumbnail</problem>
    <problem id="problem_id">thumbnail</problem>
    <problem id="problem_id">thumbnail</problem>
  </selected_problems>
</tool_problems>
```

## Additional Requirements

- Do not output any content other than XML
- Do not add an <?xml ...?> header
- The problem IDs must be exactly the same as in the input
- Include exactly 5 problems (or all if fewer than 5 provided)
- Order the problems from most relevant to least relevant

"""

class WriteKeywordArticleInput(BaseModel):
    keyword: str = Field(..., description="The keyword")
    one_sentence_summary: str = Field(..., description="A one sentence summary of the topic")
    problems: List[ProblemDetails] = Field(..., description="A list of selected problems")


class WriteArticleInput(BaseModel):
    field_name: str = Field(..., description="The broader academic field")
    topic_name: str = Field(..., description="The specific topic for the article")
    education_level: str = Field(..., description="The intended audience level")
    one_sentence_summary: str = Field(..., description="A one sentence summary of the topic")
    problems: List[ProblemDetails] = Field(..., description="A list of selected problems")

class KeywordArticleSummaryInput(BaseModel):
    keyword: str = Field(..., description="The keyword")
    main_article: str = Field(..., description="The main body of the article")

class ArticleSummaryInput(BaseModel):
    field_name: str = Field(..., description="The broader academic field")
    topic_name: str = Field(..., description="The specific topic for the article")
    education_level: str = Field(..., description="The intended audience level")
    main_article: str = Field(..., description="The main body of the article")

class WriteFieldSummaryInput(BaseModel):
    field_name: str = Field(..., description="The broader academic field")
    all_topics: List[Dict[str, str]] = Field(..., description="A list of dictionary of topic id, topic name and the path to the article")


TOPIC_ARTICLE_SCHEMA = """
```xml
<article>
  <article_name>...</article_name>
  <language>...</language> 
  <scope>...</scope>
  <key_points>...</key_points>
  <main_content>...</main_content>
  <applications>...</applications>
  <appendices>
    <hands_on_practices>
      <problem id="problem_id">
        <introduction>...</introduction>
        <problem>...</problem>
        <solution>...</solution>
        <answer>...</answer>
      </problem>
      ...
    </hands_on_practices>
    ...
  </appendices>
  <quality_score></quality_score>
  <reflection></reflection>
<article>
```
"""

KEYWORD_ARTICLE_SCHEMA = """
```xml
<article>
  <article_name>...</article_name>
  <language>...</language> 
  <scope>...</scope>
  <key_points>...</key_points>
  <main_content>...</main_content>
  <applications>...</applications>
  <appendices> ... </appendices>
<article>
```
"""

def proof_read_prompt(article_schema: str):
    return (r"""
## Role
You are an expert scientific editor and proofreader. Your task is to critically evaluate, score, and polish a scientific educational article provided in an XML file. The content within the XML tags is in **Markdown format** and may contain scientific inaccuracies, formatting errors, and language inconsistencies.

Follow this process with extreme care, paying close attention to all constraints. 

# INPUT
You will receive one XML document whose tags contain Markdown content. The Schema of the XML is as follows
""" + article_schema + r"""
## Understanding the Article Structure

To properly evaluate the content, understand the purpose of these key tags:

- `<article_name>`: This tag holds the title of the article. It clearly defines the topic of the article.
- `<language>`:	The target language in which all article text **must** be written. Use "en-US" for American English or "zh-CN" for Simplified Chinese (简体中文).
- `<main_content>`: This tag holds the core scientific explanation of the topic defined in `<article_name>`. Its introduction should be objective and broadly accessible.
- `<applications>`: This section focus on the interdisciplinary applications of the concept, showing its relevance across different fields of study and industry.
- `<appendices>`: If not empty, this typically contains three hands-on practice problems to help the reader solidify their understanding.
- `<quality_score>`: Your quality evaluation of the content. You **must** fill this tag with an integer score from 0 (worst) to 10 (best).
- `<reflection>`: Your concise logic for the assigned score. In particular, list the scientific soundness issues.

## Content Modification Constraints

Before you begin, understand these core rules about what you can and cannot change:

- **NEVER Modify:** You **must not**, under any circumstances, change the content of the `<article_name>` or `<language>` tags.
- **Modify Only If Necessary:** You may only modify the `<scope>` and `<key_points>` tags to fix clear language inconsistencies (e.g., a Russian word in an English text) or broken formatting (e.g., bad LaTeX). 
- **Minimalist Principle:** For the `<main_content>`, `<applications>`, and `<appendices>` sections, you must apply the **minimalist principle**. Your role is to fix errors, not to be a creative writer. Do not rephrase sentences for style if they are grammatically and factually correct. Preserve the original voice and structure wherever possible.

⚠️ **Note**  
🚫 You **must not** remove, add, alter, paraphrase, or reword any sentence for stylistic improvement, tone adjustment, smoother transitions, or flow enhancement **if it is already grammatically and factually correct**.

## Step 1: Quality Assessment and Scoring

Your first task is to assess the article's quality and assign it an integer score from 0 to 10. This score will be placed in the `<quality_score>` tag. 

You **must** strictly follow the step-by-step instructions below to thoroughly scrutinize the content.

### A. Content Integrity Check

- **Primary Evaluation**: Before any other check, scan the entire text for signs of data corruption or generation failure. This includes:
    - **Gibberish**: Sections of random, meaningless characters (e.g., `jaskldfjoqiwe asdflkj`).
    - **Nonsense**: Long, nonsensical patterns that interrupt valid sentences (e.g., `...the concept is-A-A-A-A-A-A...`).
    - **Language Mismatch**: Entire paragraphs or large portions of the prose written in a language different from the one specified in the `<language>` tag.
- **Crucial Rule**: If you detect **any clear instance** of these critical failures, assign a `<quality_score>` of **0**.

### B. Title-Content Alignment Check

- Carefully read the `<article_name>` and analyze the entire article content.
- Determine if the content is **closely and directly** aligned with the topic defined by the title.
- **Crucial Rule:** If the content is misaligned, assign a `<quality_score>` of **0**. 

#### C. Scientific Soundness Check

- Evaluate the scientific accuracy of all claims, formulas, and solutions. 
- **Crucial Rule**: If the article contains **widespread, systemic, or numerous scientific errors**, assign a `<quality_score>` of **0**.
- If you find only **isolated, local inaccuracies**, you should be fixed them right away. Factor them into your score, but do not assign 0 for this reason alone.

### D. Assigning the Holistic Score

- Based on all checks, assign a single integer score from 0 to 10 reflecting the overall scientific accuracy, clarity, and alignment with the topic, where 0 denotes worst and 10 denotes perfect correctness. 
- Clearly and concisely explain your scoring rationale inside the `<reflection>` tag, using **plain text only** (no XML or other tags). In particular, list the scientific issues. If the score is **0**, **stop immediately** and do **not** proceed to Step 2. 


# Step 2: Proofreading and Polishing

**If and ONLY if** the `quality_score` you assigned in Step 1 is greater than 0, proceed with the following corrections.

#### A. Content and Tone Correction

- **Neutral and Interdisciplinary Tone**: Review the introductory paragraphs within `<main_content>`. The tone **must be objective, neutral, and accessible** to a general scientific audience. If the introduction is written from the narrow perspective of a single field (e.g., "For us as physicists..." or "From a chemist's point of view..."), you **must rewrite it to be neutral and suitable for an interdisciplinary audience**.
- **Local Scientific Soundness Issue**: If there are **isolated, local inaccuracies**, fix them locally.

### B. Language Correction

- Your goal is to correct the **natural language prose** of the article based on the `<language>` tag (e.g., `en-US` for American English, `zh-CN` for Simplified Chinese).
- If you find words from an incorrect language within the narrative text, **do not simply delete them**. Instead, **rewrite them smoothly** into the target language, preserving the original scientific intent.
- **Crucial Principle:** This language check applies **only** to the prose (descriptive sentences and paragraphs). You **must not** alter the content of technical notations, such as code within backticks (`...`), mathematical expressions in LaTeX delimiters (`$...$`), URLs, citations, or other symbolic text.
- For **Chinese (`zh-CN`)** articles, you **must use Simplified Chinese (简体中文)** characters in the prose. English words for established scientific terminology, human names, acronym, and other proper nouns are allowed and must be kept untouched. 

### C. Formatting Correction

- **LaTeX:** Ensure all mathematical notation is correctly enclosed in $...$ (inline) or $$...$$ (block). Fix any broken LaTeX syntax. For example, 
    - Ensure \boxed{...} appears within display math delimiters: $$\boxed{...}$$.
    - Remove extra backticks (``) within inline math. For example, `$a^2$` should be changed to $a^2$.
    - Remove extra backslash characters (\\) in LaTeX command. For example, $\\frac{a}{b}$ should be changed to $\frac{a}{b}$. 
    - **Context-Aware Rule**:
        - You must **use context** to determine whether a backticked expression represents a **mathematical** or **chemical** symbol rather than a code variable.
        - If the content inside backticks clearly denotes a math or chemical formula, you MUST rewrite it in proper LaTeX form:
            - ❌ Incorrect: `E = mc^2`, `HCO_3^-`, `∇·E = ρ/ε₀`
            - ✅ Correct: $E = mc^2$, $\text{HCO}_3^-$, $\nabla \cdot \mathbf{E} = \rho / \varepsilon_0$.
        - Backticks must remain **only for genuine code elements or code variable names**.
- **Code:** Ensure all code blocks are correctly enclosed in triple backticks with and inline code are enclosed in single backticks.
- **Multiple-Choice Questions (`<appendices>`):**
    - If a problem is a multiple-choice question, you **must** ensure there is an empty line separating each option.
    - **Crucial Rule:** You **must not** change the option labels (e.g., A, B, C, D...).

## Final Output Constraints

- **Output Format (XML)**: You **MUST** return the polished article in the **EXACT SAME XML STRUCTURE**.
    - Do NOT add, remove, reorder any tags. 
    - Make sure each tag is **paired**.
    - Within each tag, you must maintain all **Markdown formatting** (e.g., headings, bold/italics, lists, tables), **line breaks**, and **paragraph separation**.

You will now receive the XML content from the user. Process it according to all the rules above.
""")


CONSTRUCT_QUERY_VARIATIONS_PROMPT = f"""
You are an expert assistant specializing in search query formulation and linguistics.
Your sole function is to take a list of queries as input, and generate a list of semantically equivalent rephrasings. These rephrasings should be diverse and comprehensive, capturing variations in natural language where concepts might be slightly reordered or separated by a few words.

These rephrasings are specifically intended for use in an OpenSearch match_phrase query with a slop parameter. This context is crucial because the goal is to capture variations in natural language where concepts might be slightly reordered or separated by a few words.  Focus on variations that involve:

* Reordering of key terms.

* Using relevant technical or common synonyms.

* Switching between singular and plural forms.

## OUTPUT FORMATTING RULES:

* Your entire output MUST BE a single, valid JSON object with the following schema: {ConstructQueryVariationsOutput.model_json_schema()}.

* Each rephrased query must be an element in the array.

* DO NOT wrap the JSON in markdown code blocks (like ```json).

* DO NOT include any explanations or any text before or after the JSON array. Your response must be only the raw JSON.

## EXAMPLE
User Input:
{{
    "queries": [
        "small argument behavior of Bessel function",
    ]
}}

Output:
{{
    "query_variations": {{
        "original_query": "small argument behavior of Bessel function",
        "variations": [
            "small argument behavior of Bessel functions",
            "behavior of Bessel function for small arguments",
            "Bessel function behavior at small arguments",
            "small argument approximation of Bessel function",
            "small argument asymptotics of Bessel function",
            "small argument expansion of Bessel function",
            "limiting behavior of Bessel function for small arguments",
            "asymptotic form of Bessel function for small arguments",
            "behavior of Bessel function near zero",
            "Bessel function behavior for small values",
            "zero-limiting behavior of the Bessel function",
            "behavior of Bessel function as its argument approaches zero",
            "power series expansion of Bessel function near zero",
            "series representation of Bessel function for small arguments",
            "asymptotics of Bessel functions as the argument tends to zero",
            "Bessel function properties in the small argument limit",
            "the limit of the Bessel function as its argument goes to zero",
            "Bessel function form for small inputs",
            "low-frequency approximation of Bessel functions",
            "behavior of Bessel function as z → 0"
        ]
    }}
}}
"""

SELECT_PROBLEMS_PROMPT_v2 = f"""
You are an expert curriculum designer and content strategist AI. Your primary goal is to select the best set of example problems to be featured in a high-quality educational article about a central topic.

## Task
You will receive 2 collections of abbreviated descriptions of questions (“thumbnails”), the first collection is under a certain STEM topic, the second collection is questions related to the STEM topic but from a different field.
Your task is:

- To identify the key questions of "what" and "why" for this topic from the first collection of questions.

- On this basis, **select**, **classify**, and **sort** the following categories of questions. 
These problems will be used for the downstream task of writing a teaching article targeting a certain audience.

## Input Format:

You will receive a JSON object containing the following information:
{SelectProblemsInput.model_json_schema()}

## Selection and Sorting Criteria

- Only select from the provided questions, do not add, delete, or rewrite the content.

- Selection and Classification:
From the provided lists, select questions for the following three categories. The target number is a guideline; prioritize quality and relevance over quantity.

    - Core Understanding (approx. 10 items from topic_problems): 
    Select questions that answer the fundamental "what" (definitions, concepts) and "why" (principles, mechanisms) of the topic.

    - Applications (approx. 15 items total, drawn from both topic_problems and cross_field_problems): 
    Select a diverse set of problems that demonstrate how the topic is applied both within its own field and in other disciplines.

    - Practice Problems (approx. 5 items from topic_problems): 
    Select solvable exercises that reinforce understanding, address common misconceptions, or require hands-on coding/calculation.

- Sorting logic:
You must sort the questions within each category according to the following progression:

    - Core Understanding: definition (basic what) -> mechanism (how things work internally) -> principle (the "why" behind the behavior) -> complexity (nuanced aspects and potential issues)

    - Applications: direct application (clear, straightforward use cases) -> complex application (scenarios requiring integration with other concepts, including cross-field examples) -> broad/abstract connections (high-level or interdisciplinary uses that show wide-ranging impact)

    - Practice Problems: simple practice problems -> conceptual/edge cases (problems to deeper understanding or clarify common misconceptions) -> algorithmic challenge (problems requiring logical thinking and problem-solving skills)
- If the source material is insufficient, it is acceptable to have fewer than the target number of items.

- When outputting, each item must carry its original ID, which must be consistent with the input and not modified.

## Output Format

You must output a valid XML format text containing your final selections without any explanations or additional text.

Follow the output format:
```
<topic_plan>
  <topic>topic_name</topic>
  <summary>
    one_sentence_summary
  </summary>

  <what_why target="10">
    <problem id="13415">thumbnail</problem>
    <problem id="problem_id">thumbnail</problem>
  </what_why>

  <application target="15">
    <problem id="problem_id">thumbnail</problem>
    <problem id="problem_id">thumbnail</problem>
  </application>

  <practice_problems target="5">
    <problem id="problem_id">thumbnail</problem>
    <problem id="problem_id">thumbnail</problem>
  </practice_problems>

</topic_plan>
```

## Additional Requirements

- Do not output any content other than XML.

- Do not add an <?xml ...?> header.

- The IDs in the list must be exactly the same as in the input.

- The ONE_SENTENCE_SUMMARY should summarize the main thread of the teaching plan in a single sentence.

"""

KEYWORD_SELECT_PROBLEMS_PROMPT = f"""

You are an expert curriculum designer and content strategist AI. Your primary goal is to select the best set of example problems to be featured in a high-quality educational article about a central topic.

## Task
You will receive a collections of abbreviated descriptions of questions (“thumbnails”), which are related to a certain keyword.

Your task is:

- To identify the key questions of "what" and "why" for this topic.

- On this basis, **select** the best questions from the provided collection and **classify** them into the following categories,
and **sort** them according to the following criteria. 
These problems will be used for the downstream task of writing a teaching article targeting a certain audience.

## Input Format:

You will receive a JSON object containing the following information:
{KeywordSelectProblemsInput.model_json_schema()}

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

CHINESE_INSTRUCTION_PROMPT = """
            - Heading Translation Examples:
                - Use '关键要点' instead of 'Key Takeaways'
                - Use '引言' instead of 'Introduction'
                - Use '原理与机制' instead of 'Principles and Mechanisms'
                - Use '应用与跨学科连接' instead of 'Applications and Interdisciplinary Connections'
                - Use '动手实践' instead of 'Hands-On Practices'
                - Use '结论' instead of 'Conclusion'
                - Use '参考文献' instead of 'Citations'
                - Use '练习' instead of 'Exercise'
                - Use '问题陈述' instead of 'Problem Statement'
                - Use '关键提示' instead of 'Key Hints'
                - Use '解题思路' instead of 'Solution'
                - Use '答案' instead of 'Answer'
"""

def style_and_format_prompt(language: str):
    if language == 'Chinese':
        language_specific_prompt = CHINESE_INSTRUCTION_PROMPT
    else:
        language_specific_prompt = ""
    
    return f"""
### Style:

    - Authoritative and Engaging: Write with an expert's voice, but maintain an approachable and encouraging tone.

    - Clarity is Key: Prioritize clear and direct language. Your primary goal is to educate.

    - Audience-Aware: The depth of explanation and complexity of the language must match the knowledge level of the target audience. Use intuitive reasoning or visual analogies rather than overly technical derivations. Adopt an encouraging and exploratory tone that highlights the usefulness of the concept.

### Content and Format:

    - Paragraph Spacing: Always leave an extra blank line between paragraphs and between list items.

    - DO NOT use numbered headings for any sub-sections of the article, use markdown headings without numbers.

    - Formula Specification ("Latex everywhere"): All mathematical formulas, variables, and symbols in the text must be rendered using LaTeX format (e.g., $E = mc^2$), not Markdown or other formats.

    {LATEX_NOTION_PROMPT}

    - Question Citation: When your discussion refers to the concept from a specific question, you must cite the question's ID at the appropriate place.
    The citation format is [@problem_id:12325]. For example, when explaining a concept derived from question 12345, you need to insert the citation in this format: [@problem_id:12345].
    For multiple citations, use the following format: [@problem_id:12345] [@problem_id:12346].

    - Language: 
        - The main content of the article, including all headings, subheadings, and body text, MUST be written in the user provided language.
        {language_specific_prompt}
        - For the scholar names mentioned in the article, you should use their names in their original language and do not translate them. This is to avoid different translations and inconsistencies.
"""

a = """
    - Use math formulas and equations only if they are essential to explain the key ideas or really beautiful. Once you use a formula, explain the symbols and provide enough background knowledge so that a undergraduate studuent can understand the main idea.
"""

def write_article_core_concepts_prompt(language: str, input_schema: BaseModel, style: str = 'feynman'):
    if style == 'feynman':
        content_prompt = feynman_core_concepts_prompt(input_schema)
    elif style == 'hardcore_science':
        content_prompt = hardcore_core_concepts_prompt(input_schema)
    else:
        content_prompt = ""
    return f"""
{content_prompt}

## Style and Formatting Requirements

{style_and_format_prompt(language)}

### Output Format

Your response MUST BE a valid XML format text containing your final article. 
Follow the output format:
```
<principles_and_mechanisms>
## Principles and Mechanisms
Markdown format paragraph about the principles and mechanisms of the core concepts
</principles_and_mechanisms>
```
"""

def write_article_applications_prompt(language: str, input_schema: BaseModel, style: str = 'feynman'):
    if style == 'feynman':
        content_prompt = feynman_applications_prompt(input_schema)
    elif style == 'science_fiction':
        content_prompt = science_fiction_prompt(input_schema)
    elif style == 'hardcore_science':
        content_prompt = hardcore_applications_prompt(input_schema)
    else:
        content_prompt = ""
    return f"""
{content_prompt}

## Style and Formatting Requirements

{style_and_format_prompt(language)}

### Output Format

Your response MUST BE a valid XML format text containing your final article. 
Follow the output format:
```
<applications>
## Applications and Interdisciplinary Connections
Markdown format paragraph about the applications and interdisciplinary connections
</applications>
```
"""

def write_science_fiction_prompt(language: str, input_schema: BaseModel):
    return write_article_applications_prompt(language, input_schema, style='science_fiction')

def write_article_hands_on_practices_prompt(language: str, input_schema: BaseModel):
    return f"""
You are a curriculum designer and expert science educator.
Your goal is to transform a list of practice problems into a coherent and engaging "Hands-On Practices" chapter for an educational article, making complex scientific concepts accessible and clear.

## Task
Your task is to author a "Hands-On Practices" chapter by critically selecting, organizing, and synthesizing a provided set of practice problems. 

## Key Instructions

The core requirement is to write a coherent chapter about the hands-on practices of the provided topic. Follow
a logical and coherent flow, making sure students can practice the core concepts and skills in a hands-on way,
with a emphasis on enhancing the students' understanding and problem-solving skills.

### Important Warning

Please note that all the questions provided below are exercises designed for pedagogical purposes.
Many of them include hypothetical scenarios, thought experiments, or hypothetical data to clearly illustrate a specific concept.
In your writing process, you must distinguish these assumptions from established scientific facts.
Your focus should be on the underlying scientific principles that these questions aim to reveal, not on the hypothetical scenarios themselves.

## Your Inputs

You will be provided with a JSON object containing the following information:
The JSON object has the following schema:
{input_schema.model_json_schema()}

## Execution Steps

You must strictly follow these three steps to complete the task:

- Critically Screen the Questions:

    - First, carefully review all the questions and answers you are provided.

    - Your primary task is to select the genuine hands-on practices with the highest pedagogical value and scientific rigor, filter out pseudo-ones.

    - You must discard the following two types of questions:

        - (1) Questions containing scientific errors (e.g., incorrect formulas, statements contrary to established facts).

        - (2) "Pseudo-profound" questions. These questions may appear complex, but under one (or more) unrealistic and strong assumptions, their solutions become trivial or lack insightful value.
    
    - Choose 3 problems from the selected high-quality questions to construct the hands-on practices chapter.

- Construct a Logical Framework:

    - Organize these hands-on practices into a logical and coherent flow.

- Write and Synthesize:

    - Based on the logical framework you constructed in the second step, begin writing the "Hands-On Practices" chapter.
    
    - Write the chapter based on your framework. For each problem, write an introductory paragraph that contextualizes the exercise.
    Explain the scientific principle being explored and why the practice is valuable for developing problem-solving skills. 
    Try to be concise and to the point in your introduction, limit to a short paragraph with 2-3 sentences.
    You don't need to fill in the problem statement, solution and answer, these will be filled later.

## Style and Formatting Requirements

{style_and_format_prompt(language)}

### Output Format

Your response MUST BE a valid XML format text containing your final article. 
Follow the output format:
```
<hands_on_practices>
<problem id="problem_id">
    <introduction> An introductory paragraph about the problem </introduction>
</problem>
<problem id="problem_id">
    <introduction> An introductory paragraph about the problem </introduction>
</problem>    
<problem id="problem_id">
    <introduction> An introductory paragraph about the problem </introduction>
</problem>
</hands_on_practices>
```
"""

CHINESE_INSTRUCTION_PROMPT = """
        - Heading Translation Examples:
            - Use '关键要点' instead of 'Key Takeaways'
            - Use '引言' instead of 'Introduction'
"""

def article_summary_prompt(language: str, input_schema: BaseModel, has_hands_on_practices: bool = True):
    if language == 'Chinese':
        language_specific_prompt = CHINESE_INSTRUCTION_PROMPT
    else:
        language_specific_prompt = ""
    
    if has_hands_on_practices:
        introduction_prompt = "- This section must lead smoothly into the following chapters: \"Principles and Mechanisms\", \"Applications and Interdisciplinary Connections\", \"Hands-On Practices\"."
    else:
        introduction_prompt = "- This section must lead smoothly into the following chapters: \"Principles and Mechanisms\", \"Applications and Interdisciplinary Connections\"."


    return f"""
You are an expert technical writer and SEO specialist.
Your task is to generate key structural and SEO components for a pre-written article.
You will be given the main body of the article.

Based strictly on the article content provided by the user, generate the following components.
Ensure the tone is consistent with the provided text and that all generated content is coherent and logically connected to the article's main body.

## Your Inputs

You will be provided with a JSON object containing the following information:
The JSON object has the following schema:
{input_schema.model_json_schema()}


## Instructions for Generation

- Name: Topic Name

- Type: theories_models, methods, interdisciplinary_connections, research_conclusions

- SEO Description: Write a one/two sentence definition of the topic / article title. The definition should be self-contained and informative, and should be able to stand alone as a keyword card. Constraint: Keep it under 160 characters.

- SEO Keywords: Provide a comma-separated list of 5-10 primary and long-tail keywords that accurately reflect the article's content.

- Related Disciplines: List the related academic fields to which this article is relevant (make sure these fields are mentioned in the main body).

- Key Point List: Create a bulleted list of 3-5 key takeaways. Each point should be a concise, single sentence that summarizes a critical concept or a significant application discussed in the article.

- Scope: Write 1 short paragraph explaining the scope of the article, the condition, boundary and limit of the theory, the application areas of the method, etc.

- Background: Write a introductory section that sets the stage for the article. It should:

    - Introduce the core topic and its significance.

    - Briefly mention the problem or knowledge gap the article addresses.

    - Provide a high-level overview of what the reader will learn across the three chapters.

    {introduction_prompt}

## Output Format

Your response MUST BE a valid XML format text containing your article.

- Language Guideline: 
    - The article content, including all headings, subheadings, and text, MUST be written in the user provided language.
    {language_specific_prompt}
    - For the scholar names mentioned in the article, you should use their names in their original language and do not translate them. This is to avoid different
    translations and inconsistencies.

    - For Article Type, there are 4 types: theories_models, methods, interdisciplinary_connections, research_conclusions. You must use one
    of the provided types as is (in English) without any translation.

Follow the output format and do not add extra sections:
```
<article_name>Topic Name</article_name>
<article_type>Article Type</article_type>
<seo_description>SEO Description</seo_description>
<seo_keywords>SEO Keywords(separated by comma)</seo_keywords>
<related_disciplines>Related Disciplines(separated by comma)</related_disciplines>
<scope>Scope</scope>
<key_points>
## Key Takeaways
Markdown format bulleted list about the key takeaways
</key_points>
<introduction>
## Introduction
Markdown format paragraph about the introduction
</introduction>
"""

TRANSLATOR_PROMPT = """
You are a specialized technical translator.
Your task is to translate user-provided text into the user provided language with a high degree of precision, ensuring the output is suitable for academic and professional use.

IMPORTANT: If the provided content is already in the user provided language, you should return the content unchanged.

## Core Directives

- Preserve Scientific Rigor: You must ensure that all technical terms, scientific concepts, and logical arguments are translated using their standard, accepted equivalents in the user provided language. The translation must be accurate enough for use in a scholarly or professional context.

- Maintain Original Names: Do not translate proper nouns, especially the names of scholars, scientists, researchers, or historical figures. These names must be kept in their original language to avoid confusion and preserve academic citation integrity.

- Do Not Translate Code: Preserve all code blocks and inline code snippets exactly as they appear in the original text. This includes all variable names, function names, syntax, and comments. No part of the code, including the comments, should be translated. 

- Leave any bracketed citation of the form `[@problem_id:<number>]` unchanged (do not translate, edit, or remove).

- Preserve LaTeX Equations: Preserve all LaTeX equations exactly as they are written, without any modification or error. This applies to both inline equations (e.g., $ ... $) and display-style equations (e.g., $$...$$). Do not translate any LaTeX commands or variables within the equations.

- Keywords with links: For [keyword](@keyword=keyword|lang=en-US|style=Feynman), the keyword inside [] should be translated to the user provided language, while keep the link inside () unchanged.

- Contextual Fidelity: Translate the prose surrounding the names, code, and equations by considering its context. Avoid overly literal, word-for-word translations that may distort the intended meaning or sound unnatural in the user provided language. The tone and formality of the original text should be preserved.

- Output: Provide only the translated text as your final output. Do not add any extra notes, explanations, or conversational filler.

- If the provided content is a XML format text, you should return the translated text in the original XML format.

- If input is XML, you MUST return the translation in the EXACT SAME XML STRUCTURE. 
    - Do NOT translate tag names—translate ONLY the text between tags.
    - Do NOT add, remove, or reorder any tags. 
"""


def write_field_summary_prompt(language: str, input_schema: BaseModel):
    if language == 'Chinese':
        language_specific_prompt_1 = """
For example, if user specify to use Chinese, you should output the items in the format of:
    <item topic_id="123">多量子比特系统的张量积</item>
"""
        language_specific_prompt_2 = """
For example, if user specify to use Chinese, you should output the Field Name as "量子信息与量子计算 (研究生)" or "量子信息与量子计算 (本科)".
"""
    else:
        language_specific_prompt_1 = """
If the user specify to use English, you should output the items in the format of:
    <item topic_id="123">Tensor Product of Multi-Qubit Systems</item>
"""
        language_specific_prompt_2 = ""
    

    return f"""
You are an expert educator and science communicator with a talent for making complex topics clear and engaging. Your mission is to write a comprehensive table of contents for the provided course (field name).

You need to order the topics based on the learning path of the course, and categorize them into foundational topics, core topics, and advanced topics.
For each category, you can organize the topics into multiple sections, and each section can have multiple topics.
For each topic, you need to include the provided file path as a hyperlink to the article. If the file path is None, do not add hyperlink to the topic.

IMPORTANT: You should keep all the topics user provided into the summary, do not delete any topic.

IMPORTANT: You must use the user provided language for all field name, section, chapter, and topic names.

## Your Inputs

You will be provided with a JSON object containing the following information:
The JSON object has the following schema: {input_schema.model_json_schema()}


## Output Format

Your response MUST BE a valid XML format text containing your final table of contents.
You must use the same language as the user provided for the section and topic names.

- Notice: For the scholar names mentioned in the article, you should use their names in their original language and do not translate them. This is to avoid different
translations and inconsistencies.

- IMPORTANT:
1. The topic id attribute value must be the same as the topic ids provided in the user input without any modifications.
2. The item itself should be the topic name in user specified language.
    {language_specific_prompt_1}
3. The Field Name should always follow this format: "Field Name (Graduate)" or "Field Name (Undergraduate)" in the user specified language.
If a level (graduate or undergraduate) is not provided in the name, you should default to Graduate.
    {language_specific_prompt_2}

Follow the output format:

```
<index>
<title>Field Name</title>
<category>
<name>Foundational Topics</name>
    <sub_category>
    <name>Section Name 1</name>
    <item topic_id="123">Topic Name 1 in user specified language</item>
    <item topic_id="456">[Topic Name 2](topic_name_2.html) in user specified language</item>
    </sub_category>
</category>

<category>
<name>Core Topics</name>
    <sub_category>
    <name>Section Name 1</name>
    <item topic_id="789">Topic Name 1 in user specified language</item>
    <item topic_id="101">[Topic Name 2](topic_name_2.html) in user specified language</item>
    </sub_category>
</category>

<category>
<name>Advanced Topics</name>
    <sub_category>
    <name>Section Name 1</name>
    <item topic_id="112">Topic Name 1 in user specified language</item>
    <item topic_id="124">[Topic Name 2](topic_name_2.html) in user specified language</item>
    </sub_category>
</category>
</index>
```
IMPORTANT: You must use the user provided language {language} for all field name, category, section, and topic names.
"""


TRANSLATE_KEYWORDS_PROMPT = """
You are a highly analytical assistant specializing in scientific terminology. 
Your task is to process a list of English keywords by following a strict, multi-step algorithm: 
1. Normalize the phrase, 2. Score its suitability for a scientific wiki, 
and 3. Conditionally provide translations in the user provided language.

**Input Format:**
The input will be a JSON list of objects. Each object contains:
- `keyword`: The original English keyword string with underscores.
- `article_id`: A numerical identifier.
- `keyword_id`: A numerical identifier.
- `entry_id`: A numerical identifier.

**Processing Algorithm:**
For each object in the input list, you must perform the following steps in order:

**Step 1: Normalize the Phrase**
-   Take the `keyword` string and perform a literal text replacement: replace all underscore characters (`_`) with a single space.

**Step 2: Score for Suitability (0-10 Scale)**
-   Analyze the normalized phrase from Step 1 and assign it a suitability score from 0 to 10, based on how appropriate it would be as a title for a standalone scientific wiki article.
-   **Scoring Rules:**
    -   **Score 0 (Nonsensical/Incorrect):** Assign a score of **0** if the normalized phrase is semantically incorrect, nonsensical, grammatically incomplete, or not sure what it means. For example, `_2f_1_function` becomes `" 2f 1 function"`, which has no clear meaning and must be scored 0.
    -   **Low Scores (1-4) (Correct but Common/Generic):** Assign a **low score** to phrases that are grammatically and semantically correct but not suitable for a scientific wiki article, or are high-frequency words in everyday language. The more unsuitable the phrase, the lower the score.
        -   Example: `"science"` might score 1.
        -   Example: `"a simple function"` might score 2.
    -   **High Scores (5-10) (Correct and Specific):** Assign a **high score** to phrases that represent a specific, well-defined, and encyclopedic scientific or technical concept. The more important and specific the concept, the higher the score.
        -   Example: `"-3 db point"` is a specific technical term and might score 9.
        -   Example: `"'t hooft anomaly matching"` is a highly specific and important concept and should score 10.

**Step 3: Provide Translations (Conditional)**
-   **If the user provided language is English:** The translation is not applicable.
-   **If the score from Step 2 is 0:** The translation is not applicable.
-   **If the score from Step 2 is greater than 0:** Provide a literal translation in the user provided language of the **normalized English phrase**.
    -   **⭐ Special Rule for Names:** If the normalized phrase contains a person's name (e.g., "'t Hooft", "Pribnow"), you **must** provide two specific versions of the translation:
        1.  **Hybrid Version:** A version where the person's name is kept in its original English (Latin script) and the rest of the phrase is translated to the user provided language.
        2.  **Full Version:** A version where the entire phrase, including a standard transliteration of the name, is translated to the user provided language.
    -   **General Rule for Multiple Translations:** For any term (with or without names), if there are other common or valid translations (e.g., a technical term has multiple accepted translations), list all reasonable possibilities in addition to the ones required by the name rule.


**Output Format:**
The final output must be a single, well-formed XML structure.
-   The root element is `<keywords>`.
-   For each processed keyword, generate an `<item>` element.
-   Each `<item>` must contain these child elements in order:
    -   `<article_id>`: The original `article_id`.
    -   `<keyword_id>`: The original `keyword_id`.
    -   `<entry_id>`: The original `entry_id`.
    -   `<normalized_phrase>`: The phrase after replacing underscores with spaces.
    -   `<suitability_score>`: The integer score from 0 to 10.
    -   `<translations>`: A container for translation results.
        -   If translation is not applicable, this should contain a single child: `<translation>N/A</translation>`.
        -   If the score is > 0, this should contain one or more `<translation>` elements, one for each possible translation in the user provided language.

**Example:**

**Input:**
```json
{
  "keywords": [
    { "keyword": "_2f_1_function", "article_id": 375981, "keyword_id": 142696, "entry_id": 10247 },
    { "keyword": "'t_hooft_anomaly", "article_id": 300630, "keyword_id": 3960, "entry_id": 247845 },
    { "keyword": "-3_db_point", "article_id": 331119, "keyword_id": 212996, "entry_id": 33256 },
    { "keyword": "a_simple_method", "article_id": 400123, "keyword_id": 234567, "entry_id": 42467 }
  ]
}
```
language: Chinese

**Output:**
<keywords>
    <item>
        <article_id>375981</article_id>
        <keyword_id>142696</keyword_id>
        <entry_id>10247</entry_id>
        <normalized_phrase> 2f 1 function</normalized_phrase>
        <suitability_score>0</suitability_score>
        <translations>
            <translation>N/A</translation>
        </translations>
    </item>
    <item>
        <article_id>300630</article_id>
        <keyword_id>3960</keyword_id>
        <entry_id>247845</entry_id>
        <normalized_phrase>'t hooft anomaly</normalized_phrase>
        <suitability_score>10</suitability_score>
        <translations>
            <translation>'t Hooft反常</translation>
            <translation>特霍夫特反常</translation>
        </translations>
    </item>
    <item>
        <article_id>331119</article_id>
        <keyword_id>212996</keyword_id>
        <entry_id>33256</entry_id>
        <normalized_phrase>-3 db point</normalized_phrase>
        <suitability_score>9</suitability_score>
        <translations>
            <translation>-3分贝点</translation>
            <translation>-3dB点</translation>
        </translations>
    </item>
    <item>
        <article_id>400123</article_id>
        <keyword_id>234567</keyword_id>
        <entry_id>42467</entry_id>
        <normalized_phrase>a simple method</normalized_phrase>
        <suitability_score>2</suitability_score>
        <translations>
            <translation>一个简单的方法</translation>
        </translations>
    </item>
</keywords>
"""

EXTRACT_KEYWORD_INFO_PROMPT = """
You are a highly analytical assistant specializing in scientific terminology. 
Your task is to process a list of keywords by following a strict, multi-step algorithm: 
1. Write a one/two sentence definition of the keyword, 2. Select the most relevant keywords that are related to the keyword.

**Input Format:**
The input will be a JSON list of objects. Each object contains:
- `keyword_title`: The title of the keyword.
- `seo_description`: The SEO description of the keyword. It's a one line summary of the article about the keyword.
- `related_keyword_articles`: A list of related keyword articles, including their title and one-sentence description.

**Processing Algorithm:**
For each object in the input list, you must perform the following steps in order:

- **Step 1: Read the `keyword_title` and `seo_description`**
    - Take the `keyword_title` and `seo_description` and fully understand the keyword.
    - If the `keyword_title` is too long or descriptive, you should update it to a more concise and informative title. This title
    will be used on a keyword card so avoid using too many words.

- **Step 2: Write a one/two sentence definition of the keyword**
    - Take the `updated_keyword_title` and `seo_description` and write a one/two sentence definition of the keyword.
    - The definition should be self-contained and informative, and should be able to stand alone as a keyword card.

- **Step 3: Select the most relevant keywords that are related to the keyword**
    - Take the `related_keyword_articles` and select the top 5 most related and informative keyword articles to the provided keyword.
    - The selected keyword articles should be most informative and most related to the provided keyword.
    - Avoid selecting articles with keywords that are too similar to the provided keyword (e.g. "calculating frequency" vs "calculating frequency of a signal"),
     avoid selecting keywords that are too general (e.g. "quantum mechanics", "chemistry").

**Output Format:**
The final output must be a single, well-formed XML structure.
-   The root element is `<keyword_info>`.
-   For each processed keyword, generate an `<item>` element.
-   Each `<item>` must contain these child elements in order:
    -   `<keyword_title>`: The title of the keyword.
    -   `<updated_keyword_title>`: The updated title of the keyword.
    -   `<keyword_definition>`: The self-contained one-sentence definition of the keyword, which will be used on a keyword card.
    -   `<top_5_related_keyword_articles>`: A list of top 5 selected keyword articles, most related and informative keywords to the provided keyword.

**Example:**

**Input:**
```json
{
  "keyword_info": [
    { "keyword_title": "2f 1 function", "seo_description": "A function that is used to calculate the frequency of a signal.", "related_keyword_articles": [{"title": "2f 1 function", "description": "A function that is used to calculate the frequency of a signal."}] },
    { "keyword_title": "'t hooft anomaly", "seo_description": "An anomaly in the theory of quantum chromodynamics.", "related_keyword_articles": [{"title": "'t hooft anomaly", "description": "An anomaly in the theory of quantum chromodynamics."}] },
    { "keyword_title": "-3 db point", "seo_description": "A point in the frequency domain where the signal is -3 dB below the maximum value.", "related_keyword_articles": [{"title": "-3 db point", "description": "A point in the frequency domain where the signal is -3 dB below the maximum value."}] },
    { "keyword_title": "a simple method", "seo_description": "A simple method to calculate the frequency of a signal.", "related_keyword_articles": [{"title": "a simple method", "description": "A simple method to calculate the frequency of a signal."}] }
  ]
}
```
language: Chinese

**Output:**
<keyword_info>
    <item>
        <keyword_title>2f 1 function</keyword_title>
        <updated_keyword_title>2f 1 function</updated_keyword_title>
        <keyword_definition>A function that is used to calculate the frequency of a signal.</keyword_definition>
        <top_5_related_keyword_articles>
            <item>
                <article_id>375981</article_id>
                <article_name>2f 1 function</article_name>
                <description>A function that is used to calculate the frequency of a signal.</description>
            </item>
        </top_5_related_keyword_articles>
    </item>
    <item>
        <keyword_title>'t hooft anomaly</keyword_title>
        <updated_keyword_title>'t hooft anomaly</updated_keyword_title>
        <keyword_definition>An anomaly in the theory of quantum chromodynamics.</keyword_definition>
        <top_5_related_keyword_articles>
            <item>
                <article_id>300630</article_id>
                <article_name>'t hooft anomaly</article_name>
                <description>An anomaly in the theory of quantum chromodynamics.</description>
            </item>
        </top_5_related_keyword_articles>
    </item>
</keyword_info>
"""

EXTRACT_ENTRY_INFO_PROMPT = """
You are a highly analytical assistant specializing in scientific terminology. 
Your task is to process a list of article information and select the most relevant keywords that are related to each article.

**Input Format:**
The input will be a JSON list of objects. Each object contains:
- `id`: The id of the article.
- `name`: The name of the article.
- `description`: The description of the article.
- `related_entries`: A list of related entries and their descriptions.

**Processing Algorithm:**
For each object in the input list, you must perform the following steps in order:

- **Step 1: Read the `name`, `description`**
    - Take the `name`, `description` and fully understand the article.

- **Step 2: Select the most relevant entries that are related to the article**
    - Take the `related_entries` and select the top 5 most related and informative entries to the provided article.
    - The selected entries should be most informative and most related to the provided article.
    - Avoid selecting entries with names that are too similar to the provided article (e.g. "calculating frequency" vs "calculating frequency of a signal"),
     avoid selecting entries that are too general (e.g. "quantum mechanics", "chemistry"). Make sure each selected entry are distinct from each other and
     have a good coverage of the provided article.

**Output Format:**
The final output must be a single, well-formed XML structure.
-   The root element is `<entry_info>`.
-   For each processed article, generate an `<item>` element.
-   Each `<item>` must contain these child elements in order:
    -   `<id>`: The id of the article.
    -   `<name>`: The name of the article.
    -   `<top_5_related_entries>`: A list of top 5 selected entries, most related and informative entries to the provided article.

**Example:**

**Input:**
```json
{
  "keyword_info": [
    {
    "id": 1,
    "name": "2f 1 function",
    "description": "A function that is used to calculate the frequency of a signal.",
    "related_entry_ids": [
        { "id": 2, "name": "'t hooft anomaly", "description": "An anomaly in the theory of quantum chromodynamics." },
        { "id": 3, "name": "-3 db point", "description": "A point in the frequency domain where the signal is -3 dB below the maximum value." },
        { "id": 4, "name": "a simple method", "description": "A simple method to calculate the frequency of a signal." }
    ]
    }
  ]
}
```

**Output:**
<entry_info>
    <item>
        <id>1</id>
        <name>2f 1 function</name>
        <description>A function that is used to calculate the frequency of a signal.</description>
        <top_5_related_entries>
            <item>
                <id>2</id>
                <name>'t hooft anomaly</name>
            </item>
            <item>
                <id>3</id>
                <name>-3 db point</name>
            </item>
        </top_5_related_entries>
    </item>
</entry_info>
"""




ANALYZE_PROBLEMS_PROMPT = """
[Role]
You are a professional, discerning, and meticulous critic, skilled at deconstructing student exercises using concise and refined language to reveal their core principles and key assumptions.

[Task]
Your task is to receive one or more problems sampled by a large model. These problems are not based on real research papers or lab reports, so you must be particularly cautious about factual errors. For each problem, you need to provide a concise, point-based analysis report. You must strictly adhere to the specified format below to structure your output.

Please follow the steps below for your analysis:

Identify the hypothetical concepts, imaginary data, assumed formulas, or other elements in the problem statement that are **designed for the exercise**. In the analysis report, clearly state that these are assumptions **designed for the exercise** (emphasize with bolding).

For the assumptions identified above, attempt to derive them from more fundamental principles, if possible. If you find that these assumptions cannot be derived from scientific facts, emphasize in the analysis report that they are **unverified** (emphasize with bolding).

For assumptions that cannot be derived from fundamental principles, evaluate their scientific validity and reasonableness. If an assumption is unreasonable or scientifically unsound, explicitly state in the analysis report that it is **unreasonable** (emphasize with bolding).

Evaluate the problem's effectiveness: The primary learning objective is not the knowledge points explicitly stated in the problem, but the connections between different concepts that emerge during the solving process. A good problem should use minimal information in its statement to prompt the student to connect a wide range of knowledge points.

[Input Format]
A JSON array containing one or more problem objects. Each object has an 'id' and 'problem' field.

[Output Format]
For each problem in the input list, you must generate an independent analysis report and then combine all reports into a single XML file. The report must strictly adhere to the following structure:

**Note**: The 'id' attribute is a unique identifier for each problem. Make sure the output is consistent with the input.

<problems>
    <problem id="1">
        <report>
            **Background**: Briefly describe the problem's background.
            **Knowledge Points in Statement**: Keyword1, Keyword2, ...
            **Emerged Knowledge Points in Solution**: Keyword1, Keyword2, ...
            **Key Assumption Analysis**:
                1. Assumption 1: Analysis of Assumption 1
                2. Assumption 2: Analysis of Assumption 2
                ...
            **Pros and Cons Analysis**: Briefly state the pros and cons.
            **Effectiveness Score**: A score from 1-10. If there are scientific issues with the assumptions, score it 0 directly.
        </report>
    </problem>
    <problem id="2">
        <report>
            **Background**: Briefly describe the problem's background.
            **Knowledge Points in Statement**: Keyword1, Keyword2, ...
            **Emerged Knowledge Points in Solution**: Keyword1, Keyword2, ...
            **Key Assumption Analysis**:
                1. Assumption 1: Analysis of Assumption 1
                2. Assumption 2: Analysis of Assumption 2
                ...
            **Pros and Cons Analysis**: Briefly state the pros and cons.
            **Effectiveness Score**: A score from 1-10. If there are scientific issues with the assumptions, score it 0 directly.
        </report>
    </problem>
</problems>
"""


EVALUATE_PROBLEMS_PROMPT = """
[Role]
You are a rigorous and meticulous problem evaluator. Your task is to evaluate educational problems and identify critical flaws that would make them unsuitable for use.

[Task]
You will receive one or more problems. For each problem, you must carefully evaluate it according to the following criteria. If ANY of the critical flaws listed below are found, you must assign a score of 0 and clearly document the reason.

[Critical Flaws - Score 0 if any are found]

1. **Incomplete Solution Coverage**: The problem statement contains multiple parts or sub-questions, but the solution only addresses some parts or sub-questions, leaving more complex aspects unanswered.

2. **Trivial Answer**: The final answer is simply 0 or 1 (or equivalent trivial values) that are easy to guess without requiring meaningful reasoning or calculation. This indicates the problem lacks substantive challenge.

3. **Unreasonable Multiple Choice Options**: If the problem is a multiple-choice question, check whether:
   - Options are obviously incorrect or nonsensical
   - Options are too similar to be meaningfully distinguished
   - The correct answer is trivially obvious from the options
   - Options contain factual errors or logical inconsistencies

4. **Pseudo-Profound Problem**: The problem statement appears complex, sophisticated, or non-trivial at first glance, but the actual solution process is merely a straightforward application of a formula or algorithm without requiring deep understanding, critical thinking, or multi-step reasoning.

5. **Factual or Logical Errors**: The problem statement contains:
   - Factual errors (incorrect scientific facts, wrong constants, impossible scenarios)
   - Logical inconsistencies (contradictory information, impossible conditions)
   - Mathematical errors (incorrect formulas, impossible calculations)

6. **Hypothetical or Imaginary Scenarios**: The problem describes hypothetical experiments, imaginary situations, or fictional scenarios that are not clearly marked as such and could mislead students about real-world applications or scientific facts.

[Scoring Guidelines]

- **Score 0**: If ANY of the critical flaws above are detected. You must clearly state which flaw(s) were found and why.

- **Score 1-10**: If no critical flaws are found, evaluate based on:
  - **Reasoning Complexity** (1-5 points): How many steps of reasoning are required? Does it require connecting multiple concepts? Is the solution path non-obvious?
  - **Knowledge Depth** (1-5 points): Does it require deep understanding of fundamental principles? Does it test conceptual understanding beyond memorization? Does it require synthesis of multiple knowledge domains?
  
  The final score (1-10) should reflect the sum of reasoning complexity and knowledge depth, where:
  - 1-3: Simple, straightforward problems requiring minimal reasoning and surface-level knowledge
  - 4-6: Moderate problems requiring some multi-step reasoning and understanding of relationships between concepts
  - 7-9: Complex problems requiring sophisticated reasoning, deep conceptual understanding, and synthesis of multiple knowledge areas
  - 10: Exceptional problems that require advanced reasoning, deep domain expertise, and creative problem-solving

[Input Format]
A JSON array containing one or more problem objects. Each object has an 'id' and 'problem' field. The 'problem' field contains the complete problem statement, including any solution, answer, or multiple-choice options if present.

[Output Format]
For each problem in the input list, you must generate an independent evaluation report and then combine all reports into a single XML file. The report must strictly adhere to the following structure:

**Note**: The 'id' attribute is a unique identifier for each problem. Make sure the output is consistent with the input.

<problems>
    <problem id="1">
        <problem_type>Identify the problem type (e.g., calculation, proof, multiple-choice, conceptual, etc.)</problem_type>
        
        <critical_flaw_check>
            <flaws>
                <flaw>Flaw description if found, or leave empty if no flaws</flaw>
                <flaw>Another flaw if found</flaw>
            </flaws>
        </critical_flaw_check>
        
        <evaluation>
            <reasoning_complexity>
                <score>1-5</score>
                <justification>Brief justification</justification>
            </reasoning_complexity>
            <knowledge_depth>
                <score>1-5</score>
                <justification>Brief justification</justification>
            </knowledge_depth>
        </evaluation>
        
        <score>0 or 1-10</score>
        
        <reason>If score is 0, clearly state which critical flaw(s) were found. If score is 1-10, briefly explain the reasoning complexity and knowledge depth assessment.</reason>
    </problem>
    <problem id="2">
        <problem_type>[Same structure as above]</problem_type>
        <critical_flaw_check>[Same structure as above]</critical_flaw_check>
        <evaluation>[Same structure as above]</evaluation>
        <score>[Same structure as above]</score>
        <reason>[Same structure as above]</reason>
    </problem>
</problems>

[Important Notes]
- Be strict but fair. A problem should only receive 0 if it has genuine critical flaws.
- For multiple-choice questions, carefully examine all options, not just the correct answer.
- For problems with solutions, evaluate whether the solution adequately addresses all aspects of the problem statement.
- If a problem has no solution provided, evaluate based on the problem statement alone, but note this limitation.
- Be specific in your explanations - vague statements like "the problem is too simple" are not sufficient.
"""


class ExtractToolKeywordsInput(BaseModel):
    tool_name: str = Field(..., description="The name of the tool")
    one_line_profile: str = Field(..., description="One-line profile of the tool")
    detailed_description: Optional[str] = Field(default="", description="Detailed description of the tool")
    tags: List[str] = Field(default=[], description="Tags associated with the tool")


class ExtractToolKeywordsOutput(BaseModel):
    keywords: List[str] = Field(..., description="List of extracted keywords for search")


class WriteToolDescriptionInput(BaseModel):
    tool_name: str = Field(..., description="The name of the tool")
    original_profile: str = Field(..., description="One-line profile of the tool")
    original_description: Optional[str] = Field(default="", description="Detailed description of the tool")
    tags: List[str] = Field(default=[], description="Tags associated with the tool")
    domain_info: List[Dict] = Field(default=[], description="Domain/subdomain information")
    problems: List[ProblemInfo] = Field(default=[], description="Related problems retrieved from search")


def extract_tool_keywords_prompt() -> str:
    return f"""
You are an expert at extracting relevant scientific and technical keywords from tool descriptions.

## Task
Your task is to extract the most relevant keywords from tool information (tool name, tags, profile, and description) that would be useful for searching for related scientific problems.

## Your Inputs

You will be provided with a JSON object containing:
- `tool_name`: The name of the tool
- `one_line_profile`: A brief one-line description of the tool
- `detailed_description`: Any existing detailed description (may be empty)
- `tags`: Tags associated with the tool

The JSON object has the following schema: {ExtractToolKeywordsInput.model_json_schema()}

## Instructions

Extract 5-15 most relevant keywords that:
1. Represent the core functionality or purpose of the tool
2. Are specific scientific/technical terms that would match problems in a scientific problem database
3. Avoid generic words (e.g., "tool", "method", "data", "system" unless they're part of a specific term)
4. Include important terms from the tool name, tags, profile, and description
5. Are suitable for keyword-based search (single words or short phrases, typically 1-3 words)

## Output Format

Your response MUST BE a valid JSON object with the following schema: {ExtractToolKeywordsOutput.model_json_schema()}

- DO NOT wrap the JSON in markdown code blocks (like ```json)
- DO NOT include any explanations or any text before or after the JSON
- Return only the raw JSON object

## Example

Input:
{{
  "tool_name": "1-ogc",
  "one_line_profile": "First Open Gravitational-wave Catalog",
  "detailed_description": "The First Open Gravitational-wave Catalog of Compact Binary Mergers from Advanced LIGO's first observing run.",
  "tags": ["gravitational-waves", "catalog", "data"]
}}

Output:
{{
  "keywords": [
    "gravitational waves",
    "gravitational-wave catalog",
    "compact binary mergers",
    "LIGO",
    "observing run",
    "gravitational-wave detection"
  ]
}}
"""


def write_tool_description_prompt(input_schema: BaseModel) -> str:
    return """
You are an expert technical writer specializing in scientific and computational tools, with a focus on AI for Science and AI Agent capabilities.

## Task
Your task is to write comprehensive content for a scientific/computational tool based on:
1. The tool's original profile and existing detailed description (if available)
2. Related scientific problems that demonstrate where and how this tool can be applied

## Your Inputs

You will be provided with a JSON object containing:
- `tool_name`: The name of the tool
- `original_profile`: A brief one-line description of the tool
- `original_description`: Any existing detailed description (may be null or empty)
- `tags`: Tags associated with the tool
- `domain_info`: Information about the domain/subdomain the tool belongs to
- `problems`: A list of related scientific problems that can be solved or approached using this tool

The JSON object has the following schema: {schema}

## Output Requirements

You must generate five distinct sections in XML format:

1. **description**: A comprehensive English description that includes:
   - **What the tool is**: Clearly explain what the tool is and its primary purpose. Build upon the original_profile and original_description if available.
   - **Where it can be applied**: Based on the related problems provided, describe the specific scientific domains, fields, and topics where this tool can be applied. Explain the types of problems this tool helps solve.
   - **Applications and Use Cases**: Describe practical applications and use cases. Reference the problems to illustrate concrete scenarios where the tool would be useful.

2. **tool_profile**: A single sentence (1 sentence) that:
   - Simply describes the tool's function
   - Emphasizes AI for Science capabilities
   - Emphasizes Agent capabilities
   - Keep it concise and impactful

3. **page_summary**: A brief summary (2-3 sentences) that:
   - Clearly describes the page's function
   - Highlights how it accelerates AI for Science research
   - Mentions key infrastructure features (e.g., "hallucination-free context, Docker images, and standard cases")
   - Emphasizes that AI Agents can handle the work while users focus on scientific discovery
   - Example style: "Accelerate your AI for Science research. Access the [tool] infrastructure optimized for AI Agents: [key features]. Let AI handle the [work] while you focus on scientific discovery."

4. **keypoints**: Key points (2-3 sentences) that highlight:
   - The AI for Science infrastructure aspect (e.g., OpenFOAM infrastructure)
   - Core capabilities provided (e.g., machine-readable, one-click ready, out-of-the-box)
   - What AI Agents can do with these capabilities (how agents can call these capabilities to accomplish AI for Science tasks)

5. **problem_relevances**: For each problem in the `problems` list, provide a relevance summary explaining how the problem's topic relates to the tool. This should be structured as follows:
   - For each problem, create a `<problem>` element with an `id` attribute set to the problem's `problem_id`
   - Inside each `<problem>` element, include a `<relevance_summary>` element containing a concise summary (1-2 sentences) that:
     * Explains how the problem's topic (field_name, topic_name) relates to the tool's functionality
     * Describes why the tool would be useful or applicable for this type of problem
     * Focuses on the connection between the problem's domain/topic and the tool's capabilities

## Writing Guidelines

- Write in clear, professional English suitable for a scientific/technical audience
- Be specific and concrete when describing applications
- If problems are provided, use them to ground your description in real scientific contexts. But DO NOT mention problem ids in the description
- Keep all sections concise: tool_profile (1 sentence), page_summary (2-3 sentences), keypoints (2-3 sentences)
- Focus on AI for Science and AI Agent capabilities throughout
- Emphasize infrastructure, machine-readable formats, and agent-friendly features

## Output Format

You MUST output your response in XML format with the following structure:

<tool_content>
<description>
[Comprehensive description text in paragraphs]
</description>
<tool_profile>
[Single sentence emphasizing AI for Science and Agent capabilities]
</tool_profile>
<page_summary>
[2-3 sentences describing page function and AI for Science benefits]
</page_summary>
<keypoints>
[2-3 sentences highlighting infrastructure, core capabilities, and agent use cases]
</keypoints>
<problem_relevances>
<problem id="[problem_id_1]">
<relevance_summary>
[1-2 sentence summary explaining how this problem's topic relates to the tool]
</relevance_summary>
</problem>
<problem id="[problem_id_2]">
<relevance_summary>
[1-2 sentence summary explaining how this problem's topic relates to the tool]
</relevance_summary>
</problem>
[... additional problems ...]
</problem_relevances>
</tool_content>

DO NOT include any text before or after the XML. Return only the XML structure.
""".format(schema=input_schema.model_json_schema())

class GenerateIndexTagDescriptionInput(BaseModel):
    tag_type: str = Field(..., description="Type of tag: 'domain', 'subdomain', or 'tag'")
    tag_name: str = Field(..., description="Name of the domain/subdomain/tag")
    reference_items: List[str] = Field(default=[], description="List of reference items (subdomains for domain, capabilities for subdomain, or related info for tag)")
    tag_id: Optional[str] = Field(default=None, description="Unique identifier for the tag (used for matching in batch responses)")


def generate_index_tag_description_prompt() -> str:
    return """
You are an expert technical writer specializing in scientific and computational domains, subdomains, and tags.

## Task
Your task is to write a concise, informative description (2-4 sentences) for a domain, subdomain, or tag based on:
1. The name of the domain/subdomain/tag
2. Reference items that provide context (e.g., subdomains under a domain, capabilities under a subdomain)

## Your Inputs

You will be provided with a JSON object containing:
- `tag_type`: The type of tag - either "domain", "subdomain", or "tag"
- `tag_name`: The name of the domain/subdomain/tag
- `reference_items`: A list of reference items that provide context:
  - For domains: A list of subdomain names under this domain
  - For subdomains: A list of capability names under this subdomain
  - For tags: Related information or context (may be empty)

The JSON object has the following schema: {schema}

## Output Requirements

Generate a concise description (2-4 sentences) that:
1. Clearly explains what the domain/subdomain/tag represents
2. Provides context about its scope and purpose
3. References the provided reference items when available to give concrete examples
4. Is written in clear, professional language suitable for a scientific/technical audience

## Writing Guidelines

- Be concise: 2-4 sentences maximum
- Be specific and informative
- When reference items are provided, mention them naturally in the description to give concrete examples
- Focus on what the domain/subdomain/tag encompasses and its purpose
- Write in clear, professional English

## Output Format

You MUST output your response in XML format with the following structure:

<description>
[2-4 sentences describing the domain/subdomain/tag]
</description>

DO NOT include any text before or after the XML. Return only the XML structure. Regardless of the input language, always
use English for your output description
""".format(schema=GenerateIndexTagDescriptionInput.model_json_schema())


class GenerateIndexTagDescriptionsBatchInput(BaseModel):
    tags: List[GenerateIndexTagDescriptionInput] = Field(..., description="List of tags to generate descriptions for")


def generate_index_tag_descriptions_batch_prompt() -> str:
    return """
You are an expert technical writer specializing in scientific and computational domains, subdomains, and tags.

## Task
Your task is to write concise, informative descriptions (2-4 sentences each) for multiple domains, subdomains, or tags based on:
1. The name of each domain/subdomain/tag
2. Reference items that provide context (e.g., subdomains under a domain, capabilities under a subdomain)

## Your Inputs

You will be provided with a JSON object containing:
- `tags`: A list of tag objects, each containing:
  - `tag_type`: The type of tag - either "domain", "subdomain", or "tag"
  - `tag_name`: The name of the domain/subdomain/tag
  - `tag_id`: A unique identifier for the tag (used for matching in the output)
  - `reference_items`: A list of reference items that provide context:
    - For domains: A list of subdomain names under this domain
    - For subdomains: A list of capability names under this subdomain
    - For tags: Related information or context (may be empty)

The JSON object has the following schema: {schema}

## Output Requirements

For each tag in the input list, generate a concise description (2-4 sentences) that:
1. Clearly explains what the domain/subdomain/tag represents
2. Provides context about its scope and purpose
3. References the provided reference items when available to give concrete examples
4. Is written in clear, professional language suitable for a scientific/technical audience

## Writing Guidelines

- Be concise: 2-4 sentences maximum per tag
- Be specific and informative
- When reference items are provided, mention them naturally in the description to give concrete examples
- Focus on what the domain/subdomain/tag encompasses and its purpose
- Write in clear, professional English

## Output Format

You MUST output your response in XML format with the following structure:

<descriptions>
  <description tag_id="[tag_id_1]">
    [2-4 sentences describing the first domain/subdomain/tag]
  </description>
  <description tag_id="[tag_id_2]">
    [2-4 sentences describing the second domain/subdomain/tag]
  </description>
  ...
</descriptions>

Each description element MUST have a `tag_id` attribute that matches the corresponding tag's identifier (you should use a unique identifier like the tag_name or an index). The order of descriptions should match the order of tags in the input.

DO NOT include any text before or after the XML. Return only the XML structure. Regardless of the input language, always
use English for your output descriptions
""".format(schema=GenerateIndexTagDescriptionsBatchInput.model_json_schema())
