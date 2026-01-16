from typing import Dict, List
import os
import json
import re
import dotenv
import threading
from datetime import datetime
import asyncio

from article_writer.utils.logging_config import setup_logging
from upload.db_manager import DatabaseManager
from article_writer.agents.writer_agent import WriterAgent
from article_writer.scheduler import run_jobs

dotenv.load_dotenv(override=True) 

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"pick_related_articles_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

async def get_entry_info_map(config: Dict):
    sql = f"""
        SELECT
            a.entry_id AS id,
            r.article_name AS name,
            r.seo_description AS description
        FROM articles a
        JOIN revisions r
        ON a.current_revision_id = r.revision_id
        WHERE
            a.language = %s AND a.article_type in ('Feynman_gemini-2.5-pro', 'Feynman_keyword_gemini-2.5-pro')
    """
    db_manager = DatabaseManager()
    cursor = db_manager.conn.cursor(dictionary=True)
    cursor.execute(sql, (config['language'],))
    result = cursor.fetchall()
    cursor.close()
    return {int(res['id']): res for res in result}

async def pick_articles_pipeline(article_writer: WriterAgent, config: Dict, input: Dict):
    try:
        output_file_path = os.path.join(config['output_folder'], f"{input['batch_id']}")
        if not os.path.exists(output_file_path):
            os.makedirs(output_file_path)
        # Generate keywords JSON file
        if os.path.exists(output_file_path + "/entry_nodes.json"):
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]}/entry_nodes.json already exists")
            return
        else:

            input_data = []
            entry_info_map = config["entry_info_map"]
            for item in input["entry_info_list"]:
                related_entries = []
                for related_entry_id in item["related_entry_ids"]:
                    if int(related_entry_id) not in entry_info_map:
                        continue
                    else:
                        related_entries.append(
                            {"id": related_entry_id, "name": entry_info_map[int(related_entry_id)]["name"], "description": entry_info_map[int(related_entry_id)]["description"]}
                        )
                input_data.append(
                    {"id": item["id"], "name": item["name"], "description": item["description"], "related_entries": related_entries}
                )

            entry_info_xml = await article_writer.extract_entry_info(input_data)
            if entry_info_xml is None:
                logger.error(f"[{threading.current_thread().name}] Error extracting entry info: {input['batch_id']}")
                return 1
            
            target_xml_file = os.path.join(output_file_path, "entry_nodes.xml")
            # Save entry info XML
            with open(target_xml_file, "w", encoding="utf-8") as f:
                f.write(entry_info_xml)
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]} XML extracted and saved")

            entry_info_json = await article_writer.generate_entry_info_json(input["entry_info_list"], entry_info_xml, config, input)
            if entry_info_json is None:
                logger.error(f"[{threading.current_thread().name}] Error generating entry info JSON: {input['batch_id']}")
                return 2
            with open(f"{output_file_path}/entry_nodes.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(entry_info_json, ensure_ascii=False, indent=4))
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]}/entry_nodes.json generated")

    except Exception as e:
        logger.error(
            f"[{threading.current_thread().name}] Error extracting entry info: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 3
    return

async def fallback_pick_articles(article_writer: WriterAgent, config: Dict, input: Dict):
    try:
        output_file_path = os.path.join(config['output_folder'], f"{input['batch_id']}")
        if not os.path.exists(output_file_path):
            os.makedirs(output_file_path)
        # Generate keywords JSON file
        if os.path.exists(output_file_path + "/entry_nodes.json"):
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]}/entry_nodes.json already exists")
            return
        else:

            entry_info_map = config["entry_info_map"]
            for item in input["entry_info_list"]:
                related_entries = []
                count = 0
                for related_entry_id in item["related_entry_ids"]:
                    if int(related_entry_id) not in entry_info_map:
                        continue
                    elif entry_info_map[int(related_entry_id)]["name"] is not None and entry_info_map[int(related_entry_id)]["description"] is not None:
                        related_entries.append(related_entry_id)
                        count += 1
                        if count >= 5:
                            break
                item['related_entries'] = related_entries

            entry_info_json = input["entry_info_list"]
            if entry_info_json is None:
                logger.error(f"[{threading.current_thread().name}] Error generating entry info JSON: {input['batch_id']}")
                return 2
            with open(f"{output_file_path}/entry_nodes_fallback.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(entry_info_json, ensure_ascii=False, indent=4))
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]}/entry_nodes_fallback.json generated")

    except Exception as e:
        logger.error(
            f"[{threading.current_thread().name}] Error extracting entry info: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 3
    return


def main():
    article_writer = WriterAgent()
    config = json.load(
        open("article_writer/configs/pick_related_articles.json", "r", encoding="utf-8"))

    entry_info_map = asyncio.run(get_entry_info_map(config))
    config['entry_info_map'] = entry_info_map
    
    input_folder = config["input_folder"]
    entry_info_list = []
    for field_id in os.listdir(input_folder):
        if not os.path.isdir(os.path.join(input_folder, field_id)):
            continue
        for entry_file in os.listdir(os.path.join(input_folder, field_id)):
            if not entry_file.endswith(".json"):
                continue
            with open(os.path.join(input_folder, field_id, entry_file), "r", encoding="utf-8") as f:
                entry_info = json.load(f)
            
            for item in entry_info:
                entry_info_list.append(item.copy())
    print(f"Collected {len(entry_info_list)} entry info")

    all_inputs = []
    for i in range(0, len(entry_info_list), config['batch_size']):
        input = {
            "batch_id": i//config['batch_size'],
            "entry_info_list": entry_info_list[i:i+config['batch_size']]
        }
        if os.path.exists(f"{config['output_folder']}/{input['batch_id']}/entry_nodes.json"):
            logger.debug(f"[{threading.current_thread().name}] {input['batch_id']}/entry_nodes.json already exists")
            continue
        all_inputs.append(input.copy())
    print(f"Collected {len(all_inputs)} inputs")

    run_jobs(article_writer, config, all_inputs, pick_articles_pipeline,
             config['n_workers'], config['output_folder'], retry=1)
    
    return 0

if __name__ == "__main__":
    exit(main())
