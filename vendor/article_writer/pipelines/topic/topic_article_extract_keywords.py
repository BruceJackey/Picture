from typing import Dict
import os
import json
import threading
import dotenv
from datetime import datetime
import asyncio

from article_writer.utils.logging_config import setup_logging
from article_writer.scheduler import run_jobs

dotenv.load_dotenv(override=True) 

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"extract_keywords_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

async def article_extract_keywords(config: Dict, existing_keywords: Dict):
    try:
        source_folder = config['source_folder']
        new_keywords = {}
        existing = 0

        for field in os.listdir(source_folder):
            if not os.path.isdir(os.path.join(source_folder, field)):
                continue
            for topic in os.listdir(os.path.join(source_folder, field)):
                if not os.path.isdir(os.path.join(source_folder, field, topic)):
                    continue
                if os.path.exists(os.path.join(source_folder, field, topic, topic + '.json')):
                    with open(os.path.join(source_folder, field, topic, topic + '.json'), "r", encoding="utf-8") as f:
                        input = json.load(f)
                    
                keywords = [k.strip() for k in input["seo_keywords"]]
                for keyword in keywords:
                    if keyword in existing_keywords:
                        existing += 1
                        continue
                    new_keywords[keyword] = {"source_articles": []}
            print(field, len(new_keywords), existing)
        
        keywords_list = [{"keyword": k, **v} for k, v in new_keywords.items()]
        print(len(keywords_list))
        with open(config['new_keywords_file'], "w", encoding="utf-8") as f:
            f.write(json.dumps({"keywords": keywords_list}, ensure_ascii=False, indent=4))
        return
    except Exception as e:
        logger.error(f"Error extracting keywords: {e}")
        return {}

async def query_existing_keywords(config: Dict):
    try:
        existing_keywords = {}
        for file in config['existing_keywords_files']:
            with open(file, "r", encoding="utf-8") as f:
                keywords = json.load(f)
                keywords_map = {k['keyword']: k for k in keywords['keywords']}
                existing_keywords.update(keywords_map)
        return existing_keywords
    except Exception as e:
        logger.error(f"Error querying existing keywords: {e}")
        return {}

def main():
    config = json.load(open("article_writer/configs/topic_article_extract_keywords.json", "r", encoding="utf-8"))
    existing_keywords = asyncio.run(query_existing_keywords(config))
    print(len(existing_keywords))
    asyncio.run(article_extract_keywords(config, existing_keywords))
    return 0

if __name__ == "__main__":
    main()
