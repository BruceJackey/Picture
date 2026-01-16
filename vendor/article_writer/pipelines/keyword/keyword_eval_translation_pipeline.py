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


async def keyword_eval_translate_pipeline(article_writer: WriterAgent, config: Dict, input: Dict):
    try:

        target_file_path = os.path.join(
            config['article_folder'], str(input["batch_id"]))
        target_xml_file = f"{target_file_path}/{input["batch_id"]}.xml"

        # Create keywords.csv if it doesn't exist
        keywords_csv_path = os.path.join(
            config['article_folder'], "keywords_batch.csv")
        if not os.path.exists(keywords_csv_path):
            with open(keywords_csv_path, "w", encoding="utf-8") as f:
                f.write(f"batch_id,file_path\n")

        # Create target directory if it doesn't exist
        if not os.path.exists(target_file_path):
            os.makedirs(target_file_path)

            logger.debug(
                f"[{threading.current_thread().name}] Translating {input["batch_id"]} XML to {config['language']}")

        # Generate keywords JSON file
        if os.path.exists(f"{target_file_path}/{input["batch_id"]}.json"):
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]} JSON already exists")
        else:
            # Translate to Chinese
            keywords_xml = await article_writer.translate_keywords(json.dumps(input["keywords"]), config['language'])

            if keywords_xml is None:
                logger.error(
                    f"[{threading.current_thread().name}] Translation failed for {input["batch_id"]}")
                return

            # Save translated XML
            with open(target_xml_file, "w", encoding="utf-8") as f:
                f.write(keywords_xml)
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]} XML translated and saved")

            keywords_json = await article_writer.generate_keyword_translation_json(keywords_xml, config, input)

            ## add back original keyword by mapping article_id and keyword_id
            keyword_map = {(item["article_id"], item["keyword_id"], item["entry_id"]): item["keyword"] for item in input["keywords"]}
            mapped_json = {"keywords": []}
            count = 0
            keywords_json = json.loads(keywords_json)
            for item in keywords_json["keywords"]["item"]:
                if "article_id" in item and "keyword_id" in item and "entry_id" in item:
                    if (int(item["article_id"]), int(item["keyword_id"]), int(item["entry_id"])) in keyword_map:
                        item["keyword"] = keyword_map[(int(item["article_id"]), int(item["keyword_id"]), int(item["entry_id"]))]
                        mapped_json["keywords"].append(item)
                        count += 1
                    else:
                        item["keyword"] = "N/A"
                else:
                    item["keyword"] = "N/A"
            logger.info(f"[{threading.current_thread().name}] {input["batch_id"]} {count} out of {len(input["keywords"])} keywords added back")

            with open(f"{target_file_path}/{input["batch_id"]}.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(mapped_json, ensure_ascii=False, indent=4))
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]} JSON generated")

    except Exception as e:
        logger.error(
            f"[{threading.current_thread().name}] Error translating keywords: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return
    return


def main():
    article_writer = WriterAgent()
    config = json.load(
        open("article_writer/configs/keyword_evaluate_translate.json", "r", encoding="utf-8"))
    keywords_file = config["keywords_file"]
    with open(keywords_file, "r", encoding="utf-8") as f:
        keywords = json.load(f)

    all_inputs = []
    for i in range(0, len(keywords['keywords']), config['batch_size']):
        input = {
            "batch_id": i//config['batch_size'],
            "keywords": keywords['keywords'][i:i+config['batch_size']]
        }
        if os.path.exists(f"{config['article_folder']}/{input['batch_id']}/{input['batch_id']}.json"):
            continue
        all_inputs.append(input.copy())
    print(f"Collected {len(all_inputs)} inputs")

    run_jobs(article_writer, config, all_inputs, keyword_eval_translate_pipeline,
             config['n_workers'], config['article_folder'])
    
    # merge keywords JSON files
    all_keywords = []
    for dir in os.listdir(config['article_folder']):
        if os.path.isdir(os.path.join(config['article_folder'], dir)):
            if os.path.exists(os.path.join(config['article_folder'], dir, dir + '.json')):
                with open(os.path.join(config['article_folder'], dir, dir + '.json'), "r", encoding="utf-8") as f:
                    keywords_json = json.load(f)
                for keyword in keywords_json["keywords"]:
                    if keyword.get("suitability_score") is not None and isinstance(keyword["suitability_score"], str) and keyword["suitability_score"].isdigit():
                        score = int(keyword["suitability_score"]) 
                    else:
                        score = keyword.get("suitability_score", None)
                    if config['language'] == "English":
                        all_keywords.append({
                            "keyword_id": int(keyword["keyword_id"]),
                            "keyword": keyword["keyword"],
                            "entry_id": int(keyword["entry_id"]),
                            "article_id": int(keyword["article_id"]),
                            "suitability_score": score,
                        })
                    else:
                        all_keywords.append({
                            "keyword_id": int(keyword["keyword_id"]),
                            "keyword": keyword["keyword"],
                            "entry_id": int(keyword["entry_id"]),
                            "article_id": int(keyword["article_id"]),
                            "suitability_score": score,
                            "translations": keyword.get("translations", None),
                        })
    
    print(f"Found {len(all_keywords)} keywords")
    with open(config['output_file'], "w", encoding="utf-8") as f:
        json.dump(all_keywords, f, ensure_ascii=False, indent=4)
    return 0

def combine_all_keywords():
    config = json.load(
        open("article_writer/configs/keyword_evaluate_translate.json", "r", encoding="utf-8"))
    with open(config['exisiting_all_keywords_file'], "r", encoding="utf-8") as f:
        existing_keywords = json.load(f)
    
    with open(config['output_file'], "r", encoding="utf-8") as f:
        new_keywords = json.load(f)
    all_keywords = existing_keywords + new_keywords
    print(f"Combined {len(existing_keywords)} existing keywords and {len(new_keywords)} new keywords")
    print(f"Total {len(all_keywords)} keywords")
    with open(config['merged_output_file'], "w", encoding="utf-8") as f:
        json.dump(all_keywords, f, ensure_ascii=False, indent=4)
    return 0

if __name__ == "__main__":
    exit(main())
    # exit(combine_all_keywords())
