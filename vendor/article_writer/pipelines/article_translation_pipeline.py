from typing import Dict
import os
import json
import threading
import dotenv
from datetime import datetime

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

async def translate_article_pipeline(article_writer: WriterAgent, config: Dict, input: Dict):
    try:
        file_name = input["file_name"]

        source_file_path = os.path.join(input['source_folder'], file_name.replace(' ', '_'))
        source_xml_file = f"{source_file_path}/{file_name.replace(' ', '_')}.xml"

        target_file_path = os.path.join(input['target_folder'], file_name.replace(' ', '_'))
        target_xml_file = f"{target_file_path}/{file_name.replace(' ', '_')}.xml"

        articles_csv_path = os.path.join(input['target_folder'], "articles.csv")
        if not os.path.exists(articles_csv_path):
            with open(articles_csv_path, "w", encoding="utf-8") as f:
                f.write(f"file_name,file_path\n")

        if not os.path.exists(target_file_path):
            os.makedirs(target_file_path)

        if not os.path.exists(source_xml_file):
            logger.error(f"[{threading.current_thread().name}] Source XML file not found: {source_xml_file}")
            return

        # Translate XML file
        if os.path.exists(target_xml_file):
            with open(target_xml_file, "r", encoding="utf-8") as f:
                article_xml = f.read()
        else:
            logger.debug(f"[{threading.current_thread().name}] Translating {file_name} XML to {config['language']}")
            # Read source XML
            with open(source_xml_file, "r", encoding="utf-8") as f:
                source_xml = f.read()

            # Translate to Chinese
            article_xml = await article_writer.translate(source_xml, config['language'])

            if article_xml is None:
                logger.error(f"[{threading.current_thread().name}] Translation failed for {file_name}")
                return

            # Save translated XML
            with open(target_xml_file, "w", encoding="utf-8") as f:
                f.write(article_xml)

        # Generate article in JSON
        if not os.path.exists(f"{target_file_path}/{file_name.replace(' ', '_')}.json"):
            article_json = await article_writer.generate_article_json(article_xml, None, config, input)
            with open(f"{target_file_path}/{file_name.replace(' ', '_')}.json", "w", encoding="utf-8") as f:
                article_json_str = json.dumps(article_json, ensure_ascii=False, indent=4)
                f.write(article_json_str)
        else:
            with open(f"{target_file_path}/{file_name.replace(' ', '_')}.json", "r", encoding="utf-8") as f:
                article_json = json.load(f)

        # Generate article in Markdown
        if not os.path.exists(f"{target_file_path}/{file_name.replace(' ', '_')}.md"):
            article_markdown = await article_writer.generate_article_markdown_from_json(article_json)
            with open(f"{target_file_path}/{file_name.replace(' ', '_')}.md", "w", encoding="utf-8") as f:
                f.write(article_markdown)

            # Append to articles.csv
            with open(articles_csv_path, "a", encoding="utf-8") as f:
                f.write(f"{file_name},{target_file_path}/{file_name.replace(' ', '_')}\n")

    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error translating article: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return
    return


def main():
    article_writer = WriterAgent()
    config = json.load(open("article_writer/configs/keyword_article_translate.json", "r", encoding="utf-8"))

    all_inputs = []
    for file in config["files"]:
        keywords_file = file["keywords_file"]
        with open(keywords_file, "r", encoding="utf-8") as f:
            keywords = json.load(f)

        for input in keywords['keywords']:
            input["file_name"] = input["keyword"]
            input["source_folder"] = file["source_folder"]
            input["target_folder"] = file["article_folder"]
            if not os.path.exists(input["source_folder"] + f"/{input['file_name'].replace(' ', '_')}.xml"):
                continue
            if os.path.exists(input["target_folder"] + f"/{input['file_name'].replace(' ', '_')}.json"):
                continue
            all_inputs.append(input.copy())

    run_jobs(article_writer, config, all_inputs, translate_article_pipeline, config['n_workers'], None)
    return 0

if __name__ == "__main__":
    exit(main())
