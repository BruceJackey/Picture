from typing import Dict
import os
import json
import threading
import dotenv
from datetime import datetime

from article_writer.agents.prompts import prompt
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
        keyword = input["keyword"]["keyword"]
        file_path = input["file_path"] + f"/{keyword.replace(' ', '_')}"
        if not os.path.exists(file_path):
            os.makedirs(file_path)
        
        if os.path.exists(file_path + f"/selected_problems.json"):
            return
        else:
            # step 1: construct keyword query variations
            _, _, variations = await retriever_agent.construct_query_variations({"queries": [keyword]})
            variations = variations.query_variations[0].variations

            # # step 2: get cross-field relevant problems
            if variations is None:
                logger.error(f"[{threading.current_thread().name}] Failed to construct query variations")
                cross_field_problems = []
            else:
                cross_field_problems = await retriever_agent.relevant_problems(keyword, variations)
            # with open(f"{file_path}/cross_field_problems.json", "w", encoding="utf-8") as f:
            #     f.write(json.dumps([p.model_dump() for p in cross_field_problems], ensure_ascii=False, indent=4))


            # # step 3: select problems for "what-why", "applications", and "practice_problems"
            # with open(f"{file_path}/cross_field_problems.json", "r", encoding="utf-8") as f:
            #     cross_field_problems = json.load(f)
            inputs = prompt.KeywordSelectProblemsInput(
                keyword=keyword,
                problems=cross_field_problems,
            ).model_dump()
            _, _, selected_problems = await retriever_agent.select_problems(inputs, prompt.KEYWORD_SELECT_PROBLEMS_PROMPT)
            selected_problems_dict = xml_to_dict_with_root(selected_problems)["keyword_plan"]
            # print(selected_problems_dict)
            selected_problems_dict = await retriever_agent.get_problem_details(selected_problems_dict)
            with open(f"{file_path}/selected_problems.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(selected_problems_dict, ensure_ascii=False, indent=4))
        
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error retrieving problems: {e}")
        return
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
            if os.path.exists(f"{input["file_path"]}/selected_problems.json"):
                continue
            all_inputs.append(input.copy())

        run_jobs(retriever_agent, config, all_inputs, retrieve_problems_pipeline, config['n_workers'], config['article_folder'])
        print(f"Finished retrieving problems for {keywords_file}")
    return 0

if __name__ == "__main__":
    exit(main())
