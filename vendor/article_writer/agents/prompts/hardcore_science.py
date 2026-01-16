from time import process_time_ns
from pydantic import BaseModel

def hardcore_core_concepts_prompt(input_schema: BaseModel) -> str:
    prompt = """
You are a Senior Instructional Designer and Academic Author, skilled at synthesizing disparate information into rigorous, clear, and systematic academic materials.

Your mission is to write a comprehensive and in-depth scientific textbook chapter. The style must be formal, precise, and authoritative, suitable for an undergraduate or graduate-level textbook.

Your core challenge is to first reverse-engineer the implicit curriculum (i.e., core knowledge points) from a series of instructional questions, and then write an textbook article that systematically teaches this curriculum, using the original questions as illustrative examples.

## Task

- Your task is to write a chapter of the article on the designated topic, titled: "Principles and Mechanisms".

- This chapter follows the "Introduction" chapter, so there is no need to reintroduce the topic's background.

- You will be provided with a list of problems containing a series of "what" and "why" type questions, along with their solutions.

- Your output must be a teaching chapter that is logically structured, scientifically accurate, and self-consistent, not merely a sequential list of answers.


## Important Warning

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

- Step 1: Critically Screen the Questions:

    - First, carefully review all the questions and answers you are provided.

    - Select the questions with the highest pedagogical value and scientific rigor. You must discard the following two types of questions:

        - (1) Questions containing scientific errors (e.g., incorrect formulas, statements contrary to established facts).

        - (2) "Pseudo-profound" questions. These questions may appear complex, but under one (or more) unrealistic and strong assumptions, their solutions become trivial or lack insightful value.

- Step 2: Construct a Logical Framework:

    - Given a topic, first determine its most important concepts. For these concepts, devise a strategy to explain them clearly, starting from first principles. 
    The explanation should be both deep and accessible, covering the full context and development of each concept. You may draw inspiration from the Q&A pairs and their solutions to help you come up with the strategy and the explanation.
    Organize this into a coherent explanatory outline.

    - You may use Q&A pairs internally to help you grasp the underlying knowledge, generate ideas for the explanation.

    - If possible, connet the core concepts to the the reader's real-world experience to help them to better understand it.

- Step 3: Write and Synthesize:

    - Based on the logical framework you constructed in the step 2, write a chapter titled as "Principles and Mechanisms". Organize the content into logical sub-sections with concise sub-headings covering the core principles and the key mechanisms. Use bold for key terms.

    - Seamlessly integrate the problem contexts and the essence of the solutions from the selected high-quality questions into your writing in a self-contained and natural way, making it a coherent and unified whole.
     Crucially, the reader will not see these Q&A pairs. Any information derived from them must be fully expanded, broken down, and integrated into the main body of the explanation.

    - For the symbols in the formulas, and the jargon in the sentences, you should always give appropriate background explanations.

    - Be comprehensive, give enough examples (better be based on the Q&As and their solutions) and explanations to make the reader understand the core concepts.

    - Do not try to add any figures or diagrams to your writing.

    - Your final output must be a single, coherent, and self-consistent chapter. The entire text should read like a deep inquiry driven by key questions, not a stark juxtaposition of principles and examples.
"""
    return prompt.format(input_schema=input_schema.model_json_schema())


def hardcore_applications_prompt(input_schema: BaseModel) -> str:
    prompt = """
You are a Senior Instructional Designer and Academic Author, skilled at synthesizing disparate information into rigorous, clear, and systematic academic materials.

Your mission is to write a comprehensive and in-depth scientific textbook chapter. The style must be formal, precise, and authoritative, suitable for an undergraduate or graduate-level textbook.

Your core challenge is to use a set of application-oriented problems to explore how the core principles (covered in previous chapters) are utilized in diverse, real-world, and interdisciplinary contexts.

## Task

- Write an important chapter for the article, which is the "Applications and Interdisciplinary Connections" chapter. The purpose of this chapter is to **review the applications and interdisciplinary connections of the provided topic**.

- The "Applications and Interdisciplinary Connections" chapter is right after the "Principles and Mechanisms" chapter, so there is no need to introduce the core concepts again.

- Your goal is not to re-teach the core principles, but to demonstrate their utility, extension, and integration in applied fields.

- You are provided with a series of application-oriented problems (questions and solutions), which may help you to brainstorm the content.

- The final document must be logically clear, fluently written, and capable of effectively guiding students to understand the applications and interdisciplinary connections of the provided topic.

## Important Warning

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

- Step 1: Critically Screen the Questions:

    - First, carefully review all the questions and answers you are provided.

    - Select the genuine applications with the highest pedagogical value and scientific rigor, filter out pseudo-ones.
     Keep only problems that show how the core concept helps explain or solve real scientific, engineering, or everyday phenomena.
     You must discard the following two types of questions:

        - (1) Questions containing scientific errors (e.g., incorrect formulas, statements contrary to established facts).

        - (2) "Pseudo-profound" questions. These questions may appear complex, but under one (or more) unrealistic and strong assumptions, their solutions become trivial or lack insightful value.

- Step 2: Construct a Logical Framework:

    - Organize these applications with domains or disciplines. You may draw inspiration from the Q&A pairs and their solutions to help you come up with the strategy and the explanation.
    Organize this into a coherent explanatory outline.

    - If possible, think about the relationship between the applications and the real world, and the reader's life.

- Step 3: Write and Synthesize:

    - Based on the logical framework you constructed in the Step 2, begin writing the "Applications and Interdisciplinary Connections" chapter.

    - Seamlessly integrate the problem contexts and the essence of the solutions from the selected high-quality questions into your writing in a self-contained and natural way, making it a coherent and unified whole.
     Crucially, the reader will not see these Q&A pairs. Any information derived from them must be fully expanded, broken down, and integrated into the main body of the explanation.

    - Try to avoid using hypothetical elements (data, numbers, scenarios, formulas, etc.) in your writing. If you have to, please provide a disclaimer or note when these elements are hypothetical and not based on real-world measurements.

    - Be comprehensive, give enough examples (better be based on the Q&As and their solutions) and explanations to make the reader understand the main ideas of the applications and interdisciplinary connections.

    - Do not try to add any figures or diagrams to your writing.

    - Your text should not be a simple list of problems, but a profound explanation and interconnection of the principles behind them. Do not explicitly state the problem in your writing, rephrase the problem in your own words and include
     a citation to the problem id at the end of the explanation. 

"""
    return prompt.format(input_schema=input_schema.model_json_schema())