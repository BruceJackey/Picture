from typing import Dict
import os
import json
import threading
import dotenv
from datetime import datetime
import asyncio
import random

from article_writer.agents import prompt
from article_writer.utils.xml_utils import xml_to_dict_with_root
from article_writer.utils.logging_config import setup_logging
from article_writer.agents.retriever_agent import RetrieverAgent
from article_writer.scheduler import run_jobs

dotenv.load_dotenv(override=True) 

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"retrieve_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

async def retrieve_problems_pipeline(retriever_agent: RetrieverAgent, config: Dict, input: Dict):
    try:
        keyword_entry = input["keyword"]
        keyword = keyword_entry["keyword"]
        file_path = input["file_path"] + f"/{keyword.replace(' ', '_')}"
        os.makedirs(file_path, exist_ok=True)

        if os.path.exists(os.path.join(file_path, "selected_problems.json")):
            logger.info(f"[{threading.current_thread().name}] Already processed {keyword}")
            return

        # step 1: 为每个 tokens 子关键词生成 variations，再合并去重
        merged_variations = []
        for sub_kw in keyword_entry.get("tokens", []):
            try:
                _, _, variations = await retriever_agent.construct_query_variations({"queries": [sub_kw]})
                if variations and variations.query_variations:
                    merged_variations.extend(variations.query_variations[0].variations)
                
            except Exception as e:
                logger.error(f"[{threading.current_thread().name}] Error constructing variations for {sub_kw}: {e}")
        
        merged_variations = list(set(merged_variations))
        print(f"merged_variations1: {merged_variations}")

        # step 2: 搜索 cross-field relevant problems
        if not merged_variations:
            logger.warning(f"[{threading.current_thread().name}] No variations generated for keyword {keyword}")
            cross_field_problems = []
        else:
            cross_field_problems = await retriever_agent.relevant_problems(keyword, merged_variations)

        # step 3: LLM 选题

        inputs = prompt.KeywordSelectProblemsInput(
            keyword=keyword,
            problems=cross_field_problems,
        ).model_dump()
        _, _, selected_problems = await retriever_agent.select_problems(inputs, prompt.KEYWORD_SELECT_PROBLEMS_PROMPT)
        selected_problems_dict = xml_to_dict_with_root(selected_problems)["keyword_plan"]
        selected_problems_dict = await retriever_agent.get_problem_details(selected_problems_dict)

        # Step 4: 保存结果
        output_file = os.path.join(file_path, "selected_problems.json")
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(selected_problems_dict, f, ensure_ascii=False, indent=4)

        logger.info(f"[{threading.current_thread().name}] Saved results for {keyword}")

    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error retrieving problems: {e}")
        return


def main():
    retriever_agent = RetrieverAgent()
    config = json.load(open("article_writer/configs/keyword_retrieve.json", "r", encoding="utf-8"))
    for keywords_file in config["keywords_files"]:
        with open(keywords_file, "r", encoding="utf-8") as f:
            keywords = json.load(f)

        all_inputs = []
        for keyword in keywords['keywords']:
            input = {
                "keyword": keyword,
                "file_path": config["article_folder"] + f"/{keyword['keyword'].replace(' ', '_')}"
            }
            all_inputs.append(input.copy())

        run_jobs(retriever_agent, config, all_inputs, retrieve_problems_pipeline, config['n_workers'], config['article_folder'])
        print(f"Finished retrieving problems for {keywords_file}")
    return 0

if __name__ == "__main__":
    exit(main())
