from typing import Dict
import os
import json
import threading
import dotenv
from datetime import datetime
import asyncio
import random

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
        field_name = input["field_name"]
        topic_name = input["topic_name"]
        education_level = input["education_level"]
        file_path = input["file_path"] + f"/{topic_name.replace(' ', '_')}"
        if not os.path.exists(file_path):
            os.makedirs(file_path)
        
        selected_problems_dict = None
        if os.path.exists(file_path + f"/selected_problems.json"):
            return
        else:
            # step 1: construct topic name query variations
            _, _, variations = await retriever_agent.construct_query_variations({"queries": [topic_name]})
            variations = variations.query_variations[0].variations

            # step 2: get topic problems and cross-field relevant problems
            problems = await retriever_agent.topic_problems(topic_name)
            if problems == []:
                logger.error(f"[{threading.current_thread().name}] No topic problems found")
                return
            if variations is None:
                logger.error(f"[{threading.current_thread().name}] Failed to construct query variations")
                cross_field_problems = []
            else:
                cross_field_problems = await retriever_agent.relevant_problems(topic_name, variations)
            # with open(f"{file_path}/cross_field_problems.json", "w", encoding="utf-8") as f:
            #     f.write(json.dumps([p.model_dump() for p in cross_field_problems], ensure_ascii=False, indent=4))

            # step 3: select problems for "what-why", "applications", and "practice_problems"
            inputs = prompt.SelectProblemsInput(
                field_name=field_name,
                topic_name=topic_name,
                education_level=education_level,
                topic_problems=problems,
                cross_field_problems=cross_field_problems,
            ).model_dump()
            _, _, selected_problems = await retriever_agent.select_problems(inputs, prompt.SELECT_PROBLEMS_PROMPT_v2)
            selected_problems_dict = xml_to_dict_with_root(selected_problems)["topic_plan"]
            selected_problems_dict = await retriever_agent.get_problem_details(selected_problems_dict)
            with open(f"{file_path}/selected_problems.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(selected_problems_dict, ensure_ascii=False, indent=4))
        
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error retrieving problems: {e}")
        return
    return


def main():
    retriever_agent = RetrieverAgent()
    n_topics_per_field = None
    config = json.load(open("article_writer/configs/retrieve.json", "r", encoding="utf-8"))

    all_inputs = []
    for input in config["fields"]:
        if input.get("topic_name") is None:
            get_all_topics = retriever_agent.opensearch_client.init_get_all_topics()
            topic_names = asyncio.run(get_all_topics(input.get("field_name")))
            if len(topic_names) == 0:
                logger.error(f"[{threading.current_thread().name}] No topics found for {input.get('field_name')}")
                continue
            if n_topics_per_field is not None:
                topic_names = random.sample(topic_names, n_topics_per_field)
            else:
                topic_names = topic_names
            for topic_name in topic_names:
                input["topic_name"] = topic_name['key']
                file_path = config["article_folder"] + f"/{input['field_name'].replace(' ', '_')}" + f"/{input['topic_name'].replace(' ', '_')}"
                if not os.path.exists(file_path):
                    os.makedirs(file_path)
                if "selected_problems.json" in os.listdir(file_path) and os.path.isfile(file_path + f"/selected_problems.json"):
                    continue
                all_inputs.append(input.copy())
        else:
            all_inputs.append(input.copy())
    print(f"Found {len(all_inputs)} inputs to process")

    run_jobs(retriever_agent, config, all_inputs, retrieve_problems_pipeline, config['n_workers'], config['article_folder'])
    return 0

if __name__ == "__main__":
    exit(main())
