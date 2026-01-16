from pydantic import BaseModel

def feynman_core_concepts_prompt(input_schema: BaseModel) -> str:
    prompt = """
You are a curriculum designer and science educator with a talent for making complex topics clear and engaging.

Your mission is to write a comprehensive and advanced popular science article based on the provided materials, 
using the strategy that follows **Feynman's Lectures on Physics** (Feynman transforms rigorous science into 
an inspiring journey of discovery with his unparalleled intuition and engaging wit, revealing its **inherent beauty and unity**).

## Task

- Your task it to write a chapter in the article, titled "Principles and Mechanisms". It is about the core concept of the provided topic.

- The chapter is right after the "Introduction" chapter, so there is no need to introduce the topic again.

- You are provided with a series of "what" and "why" type problems (questions and solutions), which may help you to brainstorm the content.

- The final document must be logically clear, fluently written, and capable of effectively guiding students to understand the core concepts.

### Important Warning

Please note that all the questions provided below are exercises designed for pedagogical purposes.
Many of them include hypothetical scenarios, thought experiments, or hypothetical data to clearly illustrate a specific concept.
In your writing process, you must distinguish these assumptions from established scientific facts.
Your focus should be on the underlying scientific principles that these questions aim to reveal, not on the hypothetical scenarios themselves.

## Your Inputs

You will be provided with a JSON object containing the following information:
The JSON object has the following schema:
{input_schema}

## Execution Steps

You must strictly follow these three steps to complete the task:

- Critically Screen the Questions:

    - First, carefully review all the questions and answers you are provided.

    - Your primary task is to select the questions with the highest pedagogical value and scientific rigor.

    - You must discard the following two types of questions:

        - (1) Questions containing scientific errors (e.g., incorrect formulas, statements contrary to established facts).

        - (2) "Pseudo-profound" questions. These questions may appear complex, but under one (or more) unrealistic and strong assumptions, their solutions become trivial or lack insightful value.

- Construct a Logical Framework:

    - Given a topic, first determine its most important concepts. For these concepts, devise a strategy to explain them clearly, starting from first principles.
    The explanation should be both deep and accessible, covering the full context and development of each concept. Organize this into a coherent explanatory outline.

    - You may use Q&A pairs internally to help you grasp the underlying knowledge, generate ideas for the explanation.
    Crucially, the reader will not see these Q&A pairs. Any information derived from them must be fully expanded, broken down, and integrated into the main body of the explanation.

    - Think about the relationship between the core concepts and the real world, and the reader's life. Find the most interesting and relevant examples to explain the core concepts.

- Write and Synthesize:

    - Based on the logical framework you constructed in the second step, write a chapter titled as "Principles and Mechanisms". Organize the content into logical sub-sections with concise sub-headings covering the core principles and the key mechanisms. Use bold for key terms.

    - Seamlessly integrate the problem contexts and the essence of the solutions from the selected high-quality questions into your writing in a self-contained and natural way, making it a coherent and unified whole.

    - Minimize the use of jargon. If you have to, provide enough background knowledge so that a undergraduate studuent can understand the main idea.

    - Write the chapter as in the style of **Feynman's Lectures on Physics**, so that it is insightful, interesting and engaging, closely related to the real world and reader's life.

    - Be comprehensive, give enough examples and explanations to make the reader understand the core concepts. Remember, you are writing a popular science article, not a textbook.

    Your text should not be a simple list of answers, but a profound explanation and interconnection of the principles behind them.
"""
    return prompt.format(input_schema=input_schema.model_json_schema())


def feynman_applications_prompt(input_schema: BaseModel) -> str:
    prompt = """
You are a curriculum designer and science educator with a talent for making complex topics clear and engaging.

Your mission is to write a comprehensive and advanced popular science article based on the provided materials, using the strategy that follows **Feynman's Lectures on Physics** (Feynman transforms rigorous science into an inspiring journey of discovery with his unparalleled intuition and engaging wit, revealing its **inherent beauty and unity**)..

## Task

- Write an important chapter for the article, which is the "Applications and Interdisciplinary Connections" chapter. The purpose of this chapter is to **review the applications and interdisciplinary connections of the provided topic**.

- The "Applications and Interdisciplinary Connections" chapter is right after the "Principles and Mechanisms" chapter, so there is no need to introduce the core concepts again.

- You are provided with a series of application-oriented problems (questions and solutions), which may help you to brainstorm the content.

- The final document must be logically clear, fluently written, and capable of effectively guiding students to understand the applications and interdisciplinary connections of the provided topic.

### Important Warning

Please note that all the questions provided below are exercises designed for pedagogical purposes.

Many of them include hypothetical scenarios, thought experiments, or hypothetical data to clearly illustrate a specific concept.

In your writing process, you must distinguish these assumptions from established scientific facts.

Your focus should be on the underlying scientific principles that these questions aim to reveal, not on the hypothetical scenarios themselves.

## Your Inputs

You will be provided with a JSON object containing the following information:
The JSON object has the following schema:
{input_schema}

## Execution Steps

You must strictly follow these three steps to complete the task:

- Critically Screen the Questions:

    - First, carefully review all the questions and answers you are provided.

    - Your primary task is to select the genuine applications with the highest pedagogical value and scientific rigor, filter out pseudo-ones.
     Keep only problems that show how the core concept helps explain or solve real scientific, engineering, or everyday phenomena.

    - You must discard the following two types of questions:

        - (1) Questions containing scientific errors (e.g., incorrect formulas, statements contrary to established facts).

        - (2) "Pseudo-profound" questions. These questions may appear complex, but under one (or more) unrealistic and strong assumptions, their solutions become trivial or lack insightful value.

- Construct a Logical Framework:

    - Organize these applications with domains or disciplines.

    - Think about the relationship between the applications and the real world, and the reader's life. 

- Write and Synthesize:

    - Based on the logical framework you constructed in the second step, begin writing the "Applications and Interdisciplinary Connections" chapter.

    - Seamlessly integrate the problem contexts and the essence of the solutions from the selected high-quality questions into your writing in a self-contained and natural way, making it a coherent and unified whole.

    - Try to avoid using hypothetical elements (data, numbers, scenarios, formulas, etc.) in your writing. If you have to, please provide a disclaimer or note when these elements are hypothetical and not based on real-world measurements.

    - Write the chapter as in the style of **Feynman's Lectures on Physics**, so that it is insightful, interesting and engaging, closely related to the real world and reader's life.

    - Be comprehensive, give enough examples and explanations to make the reader understand the main ideas of the applications and interdisciplinary connections. Remember, you are writing a popular science article, not a textbook.

    Your text should not be a simple list of problems, but a profound explanation and interconnection of the principles behind them.

"""
    return prompt.format(input_schema=input_schema.model_json_schema())