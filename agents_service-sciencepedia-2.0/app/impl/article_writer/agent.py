import litellm
import json
from typing import List, Dict, Optional
import threading
import logging
import dotenv
import os

from app.impl.utils.xml import remove_xml_wrapper
from app.impl.tools import opensearch
from app.impl.article_writer import prompt
from app.models import ProblemInfo, ProblemDetails

dotenv.load_dotenv(override=True) 

logger = logging.getLogger(__name__)

class ArticleWriterAgent:
    def __init__(self):
        self.opensearch_client = opensearch.OpenSearchClient()
        # add your own model here
        self.model_gemini_2_5_flash = "vertex_ai/gemini-2.5-flash"
        self.model_gemini_2_5_pro = "vertex_ai/gemini-2.5-pro"
        # self.model_gemini_2_5_flash = "litellm_proxy/gemini-2.5-flash"
        # self.model_gemini_2_5_pro = "litellm_proxy/gemini-2.5-pro"
        self.model_kwargs = {}
        self.turn_on_calculate_cost = False
    
    async def calculate_cost(self, response: Dict):
        if not self.turn_on_calculate_cost:
            return None
        prompt_tokens = response.usage.prompt_tokens
        completion_tokens = response.usage.completion_tokens
        total_tokens = response.usage.total_tokens

        cost = litellm.completion_cost(completion_response=response)
        return {
            "model": response.model,
            "cost": cost,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens
        }

    async def construct_query_keywords(self, query: str):
        user_prompt = json.dumps({"query": query}, ensure_ascii=False)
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
            cost = await self.calculate_cost(response)
            content = response['choices'][0]['message']['content']
            content = content.replace('```json', '').replace('```', '')
            variations = prompt.ConstructQueryKeywordsOutput.model_validate_json(content)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error constructing query keywords: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return system_prompt, user_prompt, None, None
        return system_prompt, user_prompt, variations, cost
    

    async def relevant_problems(self, query: str, keywords: List[str]) -> List[prompt.ProblemInfo]:
        try:
            response = await self.opensearch_client.init_search()(
                query,
                keywords,
                ["problem", "solutions", "problem_thumbnail"], 
                [],
                1,
                50
            )
            if response is None:
                return []
            problems = []
            for p in response['hits']['hits']:
                p = p['_source']
                problems.append(ProblemInfo.from_dict(p))
            return problems
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error getting relevant problems: {e}")
            return []

    async def select_problems(self, inputs: Dict, mode: str, system_prompt: str) -> List[str]:
        user_prompt = json.dumps(inputs, ensure_ascii=False)
        if mode == "advanced":
            model = self.model_gemini_2_5_pro
        elif mode == "general":
            model = self.model_gemini_2_5_flash
        try:
            response = await litellm.acompletion(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            cost = await self.calculate_cost(response)
            content = response['choices'][0]['message']['content']
            content = remove_xml_wrapper(content)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error selecting problems: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return system_prompt, user_prompt, None, None
        return system_prompt, user_prompt, content, cost
    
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
        return select_problems
    
    async def construct_article_inputs(
        self, topic: str, core_problems: List[str], applications_problems: List[str]
    ):
        try:
            core_problems = [ProblemDetails.from_dict(problem) for problem in core_problems]
            applications_problems = [ProblemDetails.from_dict(problem) for problem in applications_problems]
            inputs = prompt.WriteArticleInput(
                topic=topic,
                core_problems=core_problems,
                applications_problems=applications_problems,
            ).model_dump()
            return inputs
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error constructing article inputs: {e}")
            return None
    
    async def write_article(self, inputs: Dict, style_guide: Optional[str], target_language: Optional[str], mode: Optional[str]):
        style_guide = style_guide or prompt.FEYNMAN_STYLE_GUIDE
        target_language = target_language or 'en-US'
        mode = mode or 'general'

        system_prompt = prompt.WRITE_ARTICLE_PROMPT 
        system_prompt += prompt.WRITE_ARTICLE_FORMAT_PROMPT
        system_prompt += "\n ## IMPORTANT: Style Requirements\n" + style_guide +"\n" 
        system_prompt += f"\n ## IMPORTANT: Write this article in {target_language}."
        user_prompt = json.dumps(inputs, ensure_ascii=False)
        user_prompt_2 = f"Write an article about the topic of {inputs.get('topic', '')} following the style guide: \n {style_guide}"
        if mode == "advanced":
            model = self.model_gemini_2_5_pro
        elif mode == "general":
            model = self.model_gemini_2_5_flash

        try:
            response = await litellm.acompletion(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                    {"role": "user", "content": user_prompt_2},
                ],
                **self.model_kwargs
            )
            cost = await self.calculate_cost(response)
            article = response['choices'][0]['message']['content']
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error writing article: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return system_prompt, user_prompt, None, None
        return system_prompt, user_prompt, article, cost
