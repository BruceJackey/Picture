import litellm
import json
from typing import List, Dict
import threading
import dotenv
import os
import logging

from article_writer.utils.logging_config import get_logger
from article_writer.utils.xml_utils import remove_xml_wrapper
import article_writer.tools.openapi as openapi
import article_writer.tools.opensearch as opensearch
import article_writer.agents.prompts.prompt as prompt

dotenv.load_dotenv(override=True) 

logger = get_logger(__name__)
logger.setLevel(logging.INFO)

litellm_logger = get_logger("LiteLLM")
litellm_logger.setLevel(logging.WARNING)

opensearch_logger = get_logger("opensearch")
opensearch_logger.setLevel(logging.WARNING)

class RetrieverAgent:
    def __init__(self):
        self.openapi_client = openapi.OpenAPIClient()
        self.opensearch_client = opensearch.OpenSearchClient()
        # add your own model here
        self.model_gemini_2_5_flash = "litellm_proxy/gemini-2.5-flash"
        self.model_gemini_2_5_pro = "litellm_proxy/gemini-2.5-pro"
        self.model_gemini_3_pro = "litellm_proxy/gemini-3-pro-preview"
        self.model_kwargs = {}

    async def construct_query_variations(self, inputs: Dict):
        user_prompt = json.dumps(inputs, ensure_ascii=False)
        system_prompt = prompt.CONSTRUCT_QUERY_VARIATIONS_PROMPT
        try:
            response = await litellm.acompletion(
                model=self.model_gemini_2_5_flash,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            content = content.replace('```json', '').replace('```', '')
            variations = prompt.ConstructQueryVariationsOutput.model_validate_json(content)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error constructing query variations: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return system_prompt, user_prompt, None
        return system_prompt, user_prompt, variations
    
    async def topic_problems(self, topic_name: str) -> List[prompt.ProblemInfo]:
        try:
            response = await self.opensearch_client.init_search_by_topic()(topic_name)
            if response is None:
                return []
            problems = []
            for p in response['hits']['hits']:
                p = p['_source']
                problems.append(prompt.ProblemInfo.from_dict(p))
            return problems
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error getting topic problems: {e}")
            return []

    async def relevant_problems(self, topic_name: str, variations: List[str], count: int = 50) -> List[prompt.ProblemInfo]:
        try:
            response = await self.opensearch_client.init_search()(
                topic_name,
                variations,
                ["problem", "solutions", "problem_thumbnail"], 
                ['topic_name'],
                1,
                count
            )
            if response is None:
                return []
            problems = []
            for p in response['hits']['hits']:
                p = p['_source']
                problems.append(prompt.ProblemInfo.from_dict(p))
            return problems
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error getting relevant problems: {e}")
            return []

    async def select_problems(self, inputs: Dict, system_prompt: str) -> List[str]:
        user_prompt = json.dumps(inputs, ensure_ascii=False)
        try:
            response = await litellm.acompletion(
                model=self.model_gemini_2_5_pro,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            content = remove_xml_wrapper(content)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error selecting problems: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return system_prompt, user_prompt, None
        return system_prompt, user_prompt, content
    
    async def get_problem_details(self, select_problems: Dict):
        async def get_details_by_id(problem_ids: List[str]):
            if problem_ids is None or problem_ids == []:
                return []
            problems = []
            try:
                response = await self.opensearch_client.init_mget()(
                    body={'ids': problem_ids}
                )
                if response is None:
                    return []
                for doc in response['docs']:
                    if doc['found']:
                        problems.append(prompt.ProblemDetails.from_dict(doc['_source']).model_dump())
                    else:
                        logger.error(f"Document {doc['_id']} not found.")
            except Exception as e:
                logger.error(f"[{threading.current_thread().name}] Error getting problem details: {e}")
            return problems

        problem_ids = []
        for problem in select_problems.get('what_why', {}).get('problem', []):
            problem_ids.append(problem.get('id'))
        select_problems['what_why'] = await get_details_by_id(problem_ids)

        problem_ids = []
        for problem in select_problems.get('application', {}).get('problem', []):
            problem_ids.append(problem.get('id'))
        select_problems['application'] = await get_details_by_id(problem_ids)

        problem_ids = []
        for problem in select_problems.get('practice_problems', {}).get('problem', []):
            problem_ids.append(problem.get('id'))
        select_problems['practice_problems'] = await get_details_by_id(problem_ids)
        return select_problems
    

    async def write_problem_details(self, problems: List[prompt.ProblemDetails], file_path: str):
        if not os.path.exists(file_path):
            os.makedirs(file_path)
        for problem in problems:
            report = ""

            report += f"## Problem {problem.problem_id} \n\n"
            if 'field_name' in problem:
                report += f"**Field**: {problem.field_name} \n\n"
            if 'topic_name' in problem:
                report += f"**Topic**: {problem.topic_name} \n\n"
            report += f"**Thumbnail**: {problem.thumbnail}\n\n"
                    
            if problem.problem:
                report += "### Problem\n\n"
                problem_text = problem.problem
                report += f"{problem_text}\n\n"
                    
            if problem.solutions:
                solution = problem.solutions
                report += f"### Solution\n\n"
                report += f"{solution.get('solution')}\n\n"
                    
                report += "### Answer\n\n"
                report += f"{solution.get('answer')}\n\n"

            with open(f"{file_path}/{problem.problem_id}.md", "w", encoding="utf-8") as f:
                f.write(report)

            # html_content = await self.openapi_client.init_convert_to_html()(f"{file_path}/{problem.problem_id}.md")
            # with open(f"{file_path}/{problem.problem_id}.html", "w", encoding="utf-8") as f:
            #     f.write(html_content)
        return
