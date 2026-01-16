import litellm
import json
from typing import Optional
import threading
import logging
import dotenv

from app.impl.utils.xml import remove_xml_wrapper, xml_to_dict
from app.impl.knowledge_parser import prompt

dotenv.load_dotenv(override=True) 

logger = logging.getLogger(__name__)

class KnowledgeParserAgent:
    def __init__(self):
        # add your own model here
        self.model_gemini_2_5_flash = "litellm_proxy/gemini-2.5-flash"
        self.model_gemini_2_5_pro = "litellm_proxy/gemini-2.5-pro"
        self.model_kwargs = {}
    
    async def parse_knowledge(self, input_txt: str, target_language: Optional[str], model_name: Optional[str]):
        target_language = target_language or 'en-US'
        model_name = model_name or 'gemini-2.5-pro'

        system_prompt = prompt.PARSE_KNOWLEDGE_PROMPT
        system_prompt += f"\n ## IMPORTANT: Output the structured knowledge in {target_language}."
        user_prompt = "# Input Text:\n" + input_txt + "\n\n" + "# Output Language:\n" + target_language

        if model_name == "gemini-2.5-pro":
            model = self.model_gemini_2_5_pro
        elif model_name == "gemini-2.5-flash":
            model = self.model_gemini_2_5_flash

        try:
            response = await litellm.acompletion(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                **self.model_kwargs
            )
            structured_knowledge = response['choices'][0]['message']['content']
            structured_knowledge = remove_xml_wrapper(structured_knowledge)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error parsing knowledge: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return system_prompt, user_prompt, None
        return system_prompt, user_prompt, structured_knowledge
    
    async def transform_to_dict(self, structured_knowledge: str):
        try:
            structured_knowledge = remove_xml_wrapper(structured_knowledge)
            structured_knowledge_dict = xml_to_dict(structured_knowledge)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error transforming to dict: {e}")
            return None
        return structured_knowledge_dict
