import traceback
import logging
import asyncio
import json
from typing import Optional, Dict

from app.impl.knowledge_parser.agent import KnowledgeParserAgent
from app.models import KnowledgeParseContent

logger = logging.getLogger(__name__)

async def get_input_txt(input_txt_link: str):
    with open(input_txt_link, "r") as f:
        input_txt = f.read()
    return input_txt

async def save_structured_knowledge(result: Dict, file_name: str):
    with open(f"{file_name}.json", "w") as f:
        f.write(json.dumps(result, ensure_ascii=False, indent=4))

async def parse_knowledge_pipeline(
    input_txt_link: str, target_language: Optional[str], model_name: Optional[str]
) -> KnowledgeParseContent:
    """Parse knowledge and upload based on the input text."""
    try:
        knowledge_parser_agent = KnowledgeParserAgent()

        # step 1: get input text
        input_txt = await get_input_txt(input_txt_link)

        # step 2: parse knowledge and upload raw xml file
        _, _, structured_knowledge = await knowledge_parser_agent.parse_knowledge(input_txt, target_language, model_name)
        result = KnowledgeParseContent(
            input_txt_link=input_txt_link,
            language=target_language,
            model_name=model_name or "gemini-2.5-flash",
            structured_knowledge=structured_knowledge,
        )
        await save_structured_knowledge(result.model_dump(), "structured_knowledge")

        # step 3: transform to json and upload json file
        try:
            structured_knowledge_dict = await knowledge_parser_agent.transform_to_dict(structured_knowledge)
            full_result = result.model_dump().copy()
            full_result['structured_knowledge'] = structured_knowledge_dict
            await save_structured_knowledge(full_result, "fully_structured_knowledge")
        except Exception as e:
            logger.error(f"Error transforming to json: {e}")
        return result
    except Exception as e:
        logger.error(f"Error parsing knowledge: {e}", traceback.format_exc())
        return

if __name__ == "__main__":
    asyncio.run(parse_knowledge_pipeline(
        input_txt_link="./paper_e3fbb5eb0864.txt",
        target_language="en-US",
        model_name="gemini-2.5-flash"
    ))
