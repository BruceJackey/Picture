from typing import Dict
import threading
import dotenv
from datetime import datetime
from pathlib import Path
import os
import json

from article_writer.agents.prompts import prompt
from article_writer.agents.writer_agent import WriterAgent
from article_writer.tools.db_manager import DatabaseManager
from article_writer.scheduler import run_jobs
from article_writer.utils import index2html
from article_writer.utils.xml_utils import xml_to_dict_with_root
from article_writer.utils.logging_config import setup_logging
    
dotenv.load_dotenv(override=True) 

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"index_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

def check_index_json(index_json: str, all_topics: Dict):
    index_dict = json.loads(index_json)
    db_topics = set([topic['topic_id'] for topic in all_topics['results']])
    index_topics = set()
    for category in index_dict['child_nodes']:
        for chapter in category['child_nodes']:
            for topic in chapter['child_nodes']:
                if topic['topic_id'] is None or topic['topic_id'] not in db_topics:
                    logger.error(f"[{threading.current_thread().name}] topic_id is None or not in db topics")
                    chapter['child_nodes'].remove(topic)
                else:
                    index_topics.add(topic['topic_id'])
    if len(index_topics) <= len(db_topics) - 10:
        logger.error(f"[{threading.current_thread().name}] More than 10 topics are missing from the index file")
        logger.error(f"[{threading.current_thread().name}] index file topics length: {len(index_topics)}, database topics length: {len(db_topics)}")
        return False, index_dict
    return True, index_dict
    
async def write_field_index_pipeline(article_writer: WriterAgent, config: Dict, input: Dict):
    try:
        field_name = input["field_name"]
        db_manager = DatabaseManager()
        all_topics = db_manager.database_get_topics(field_name)
        if all_topics == []:
            logger.error(f"[{threading.current_thread().name}] No topics found")
            return
        
        # if os.path.exists(f"{input['file_path']}/index.json"):
        #     return

        html_files = [f for f in Path(input["file_path"]).rglob('*.html')]
        html_files = [
            f for f in html_files
            if f.name != 'index.html'
            and not f.name.split('.')[0].isdigit()
        ]
        html_files_dict = {
            filename.name.replace('.html', '').replace('_', ' '): str(filename).split('/')[-2] + '/' + filename.name
            for filename in html_files
        }

        input_dict = {
            "field_name": field_name,
            "all_topics": [
                {
                    "topic_id": str(t['topic_id']),
                    "topic_name": t['topic_name'],
                    "file_path": html_files_dict.get(t['topic_name'], 'None')
                } for t in all_topics['results']
            ]
        }
        input_dict = prompt.WriteFieldSummaryInput(**input_dict)
        _, _, summary = await article_writer.write_field_summary(input_dict, config)
        with open(f"{input['file_path']}/index.xml", "w", encoding="utf-8") as f:
            f.write(summary)

        index_dict = xml_to_dict_with_root(summary)["index"]
        index_html = index2html.generate_html_from_index(index_dict.copy())
        with open(f"{input['file_path']}/index.html", "w", encoding="utf-8") as f:
            f.write(index_html)

        index_dict['language'] = config['language']
        index_dict['field_id'] = all_topics['results'][0]['field_id']
        index_json = await article_writer.generate_index_json(index_dict.copy(), input, config)

        is_valid, index_dict = check_index_json(index_json, all_topics)
        if not is_valid:
            logger.error(f"[{threading.current_thread().name}] Index json is not valid")
            with open(f"{input['file_path']}/error_index.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(index_dict, ensure_ascii=False, indent=4))
            return
        else:
            with open(f"{input['file_path']}/index.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(index_dict, ensure_ascii=False, indent=4))

    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error writing field index: {e}")
        return
    return


def main():
    article_writer = WriterAgent()
    config = json.load(open('article_writer/configs/index.json', 'r'))
    if config['fields'] == []:
        inputs = []
        if config.get('index_folders') is not None:
            for folder in config['index_folders']:
                fields = []
                for field_name in os.listdir(folder):
                    if '.' not in field_name and os.path.isdir(os.path.join(folder, field_name)):
                        # if there are folders in field_name folder
                        if len(os.listdir(os.path.join(folder, field_name))) > 0:
                            if not os.path.exists(os.path.join(folder, field_name, 'index.json')):
                                fields.append(field_name)
                inputs += [
                    {
                        "field_name": field_name.replace('_', ' '),
                        "difficulty": (
                            'undergraduate' if 'Undergraduate' in field_name else 'graduate'
                        ),
                        "target_folder": os.path.join(folder, field_name)
                    }
                    for field_name in fields
                ]
        elif config.get('index_folder') is not None:
            fields = []
            for field_name in os.listdir(folder):
                if '.' not in field_name and os.path.isdir(os.path.join(folder, field_name)):
                    # if there are folders in field_name folder
                    if len(os.listdir(os.path.join(folder, field_name))) > 0:
                        if not os.path.exists(os.path.join(folder, field_name, 'index.json')):
                            fields.append(field_name)
            inputs = [
                {
                    "field_name": field_name.replace('_', ' '),
                    "difficulty": (
                        'undergraduate' if 'Undergraduate' in field_name else 'graduate'
                    ),
                    "target_folder": os.path.join(config['index_folder'], field_name)
                }
                for field_name in fields
            ]
    else:
        inputs = [
            {
                "field_name": field_name.replace('_', ' '),
                "difficulty": (
                    'undergraduate' if 'Undergraduate' in field_name else 'graduate'
                ),
                "target_folder": os.path.join(config['index_folder'], field_name)
            }
            for field_name in config['fields']
        ]
    run_jobs(article_writer, config, inputs, write_field_index_pipeline, config['n_workers'], None)
    return 0

if __name__ == "__main__":
    exit(main())
