from typing import Dict
import os
import json
import threading
import dotenv
from datetime import datetime
import random

from article_writer.utils.logging_config import setup_logging
from article_writer.agents.writer_agent import WriterAgent
from article_writer.scheduler import run_jobs

dotenv.load_dotenv(override=True) 

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"article_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

async def fix_article_xml_convert_pipeline(article_writer: WriterAgent, config: Dict, input: Dict):
    try:
        field_name = input["field_name"]
        topic_name = input["topic_name"]
        education_level = input["education_level"]
        file_path = input["file_path"] + f"/{topic_name.replace(' ', '_')}"
        if not os.path.exists(input["file_path"] + "/fix_xml_topics.csv"):
            with open(input["file_path"] + "/fix_xml_topics.csv", "w", encoding="utf-8") as f:
                f.write(f"topic_name,file_path\n")
        if not os.path.exists(file_path):
            os.makedirs(file_path)
        
        selected_problems_dict = None
        source_file_path = os.path.join(config['source_folder'], field_name.replace(' ', '_'), topic_name.replace(' ', '_'))
        if os.path.exists(source_file_path + f"/selected_problems.json"):
            with open(f"{source_file_path}/selected_problems.json", "r", encoding="utf-8") as f:
                selected_problems_dict = json.load(f)
        else:
            logger.error(f"[{threading.current_thread().name}] {topic_name} selected_problems.json not found")
            return
        
        if os.path.exists(file_path + f"/{topic_name.replace(' ', '_')}.xml"):
            logger.debug(f"[{threading.current_thread().name}] {topic_name} json and xml files already exists")
            with open(f"{file_path}/{topic_name.replace(' ', '_')}.xml", "r", encoding="utf-8") as f:
                article_xml = f.read()
            
            one_sentence_summary = selected_problems_dict.get('summary', '')

            hands_on_practice_problems = selected_problems_dict.get('practice_problems', [])
            if hands_on_practice_problems == []:
                logger.error(f"[{threading.current_thread().name}] No hands-on practice problems found")
                return
            hands_on_inputs = await article_writer.construct_article_chapter_inputs(field_name, topic_name, education_level, one_sentence_summary, hands_on_practice_problems)
            
            # generate article in json, markdown, and html format
            article_json = await article_writer.generate_article_json(article_xml, hands_on_inputs, config, input)
            with open(f"{file_path}/{topic_name.replace(' ', '_')}.json", "w", encoding="utf-8") as f:
                f.write(article_json)
        else:
            logger.error(f"[{threading.current_thread().name}] {topic_name} xml file not found")
            return
        
        if os.path.exists(file_path + f"/{topic_name.replace(' ', '_')}.md"):
            logger.debug(f"[{threading.current_thread().name}] {topic_name} md already exists")
        else:
            article_markdown = await article_writer.generate_article_markdown_from_json(article_json)
            with open(f"{file_path}/{topic_name.replace(' ', '_')}.md", "w", encoding="utf-8") as f:
                f.write(article_markdown)
        
            with open(input["file_path"] + "/fix_xml_topics.csv", "a", encoding="utf-8") as f:
                f.write(f"{topic_name},{file_path}/{topic_name.replace(' ', '_')}\n")
        
        # convert_to_html = article_writer.openapi_client.init_convert_to_html()
        # html_content = await convert_to_html(f"{file_path}/{topic_name.replace(' ', '_')}.md")
        # if html_content is None:
        #     logger.error(f"[{threading.current_thread().name}] Failed to convert article to html")
        #     return
        # with open(f"{file_path}/{topic_name.replace(' ', '_')}.html", "w", encoding="utf-8") as f:
        #     f.write(html_content)
        
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error writing article: {e}")
        return
    return


def main():
    article_writer = WriterAgent()
    n_topics_per_field = None
    config = json.load(open("article_writer/configs/fix_article_xml_convert.json", "r", encoding="utf-8"))

    all_inputs = []
    for input in config["fields"]:
        field_folder = os.path.join(config['article_folder'], input.get("field_name").replace(' ', '_'))
        if input.get("topic_name") is None and os.path.exists(field_folder):
            # get all folders in the field folder
            source_field_folder = os.path.join(config['source_folder'], input.get("field_name").replace(' ', '_'))
            topic_folders = [f for f in os.listdir(source_field_folder) if os.path.isdir(os.path.join(source_field_folder, f))]
            if n_topics_per_field is not None:
                topic_folders = random.sample(topic_folders, n_topics_per_field)
            for folder in topic_folders:
                input["topic_name"] = os.path.basename(folder).replace('_', ' ')
                all_inputs.append(input.copy())
        else:
            all_inputs.append(input.copy())

    run_jobs(article_writer, config, all_inputs, fix_article_xml_convert_pipeline, config['n_workers'], config['article_folder'])
    return 0

if __name__ == "__main__":
    exit(main())
