from pydantic import BaseModel

def science_fiction_prompt(input_schema: BaseModel) -> str:
    prompt = """
You are a science fiction writer.

## Task
Your mission is to write a comprehensive science fiction story related to the given topic. The story should be engaging, interesting and exciting, so that a high-school student can enjoy reading it.

## Your Inputs

You will be provided with a JSON object containing the following information:
The JSON object has the following schema:
{input_schema}

You can use the problems and solutions to brainstorm your story.

## Important Warning

Please note that all the questions provided below are exercises designed for pedagogical purposes.
Many of them include hypothetical scenarios, thought experiments, or hypothetical data to clearly illustrate a specific concept.
Distinguish these assumptions from established scientific facts.


## Write and Synthesize:

    - Draw inspiration from the selected problems and solutions, find the underlying scientific principles and the key concepts of the topic. There is no need to use all the problems and solutions, pick whatever you think is the most interesting and relevant to the story.

    - Come up with a plot that seamlessly integrates the scientific principles and key concepts into **a coherent and engaging story plot**. 

    - Write a **comprehensive** science fiction story with a good plot, well-developed characters. It should be engaging, interesting and exciting, and easy to read.
    
    - If you have to use jargon and scientific terms, you should provide enough background knowledge so that a high-school studuent can understand the main idea, and meanwhile smoothly integrated into the story, so that the reader can understand the story without being distracted by the technical details.

## Instructions

    - Prioritize the story over the educational content. The main goal is to entertain the reader, not to educate them.

    - When you use scientific principles and key concepts, you need to make sure the underlying principles and concepts are correct and consistent. 

    - Avoid to use math formulas and equations and minimize the use of scientific terms. If you have to, provide enough background knowledge so that a high-school studuent can understand the main idea.

    - It is a novel, not a scientific paper or a textbook. Properly hidden the details of the problems and solutions, avoid too technical.

    - There is no need to use all the problems and solutions, you just need to use some of them to as the scientific background of the story.
"""
    return prompt.format(input_schema=input_schema.model_json_schema())