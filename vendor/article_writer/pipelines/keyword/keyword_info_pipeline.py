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

async def keyword_info_pipeline(article_writer: WriterAgent, config: Dict, input: Dict):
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
                f"[{threading.current_thread().name}] Extract keywords info {input["batch_id"]} XML")

        # Generate keywords JSON file
        if os.path.exists(f"{target_file_path}/{input["batch_id"]}.json"):
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]} JSON already exists")
        else:
            input_info = {
                "keyword_info": 
                [
                    {
                        "keyword_title": keyword_info["keyword_title"],
                        "seo_description": keyword_info["seo_description"],
                        "related_keyword_articles": keyword_info["related_articles"]
                    }
                    for keyword_info in input['keywords']
                ]
            }

            keywords_xml = await article_writer.extract_keyword_info(json.dumps(input_info))

            if keywords_xml is None:
                logger.error(
                    f"[{threading.current_thread().name}] Extract keywords info failed for {input["batch_id"]}")
                return

            # Save translated XML
            with open(target_xml_file, "w", encoding="utf-8") as f:
                f.write(keywords_xml)
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]} XML extracted and saved")

            keywords_json = await article_writer.generate_keyword_info_json(keywords_xml, config, input)
            with open(f"{target_file_path}/{input["batch_id"]}_keyword_info.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(keywords_json, ensure_ascii=False, indent=4))

            ## add back original keyword by mapping keyword_title
            keyword_map = {item["keyword_title"]: item for item in input["keywords"]}

            mapped_json = {"keyword_info": []}
            count = 0
            for keyword_title, keyword_info in keyword_map.items():
                if keyword_title in keywords_json:
                    keyword_info.update(keywords_json[keyword_title])
                    mapped_json["keyword_info"].append(keyword_info)
                    count += 1
                else:
                    logger.error(f"[{threading.current_thread().name}] keyword {keyword_title} not found")
                    continue
            logger.info(f"[{threading.current_thread().name}] {count} out of {len(input["keywords"])} keywords added back")

            with open(f"{target_file_path}/{input["batch_id"]}.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(mapped_json, ensure_ascii=False, indent=4))
            logger.debug(
                f"[{threading.current_thread().name}] {input["batch_id"]} JSON generated")

    except Exception as e:
        logger.error(
            f"[{threading.current_thread().name}] Error extracting keywords info: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return
    return

def main():
    article_writer = WriterAgent()
    config = json.load(
        open("article_writer/configs/keyword_info.json", "r", encoding="utf-8"))
    keywords_file = config["keywords_file"]
    with open(keywords_file, "r", encoding="utf-8") as f:
        keywords = json.load(f)

    all_inputs = []
    for i in range(0, len(keywords), config['batch_size']):
        input = {
            "batch_id": i//config['batch_size'],
            "keywords": keywords[i:i+config['batch_size']]
        }
        if os.path.exists(f"{config['article_folder']}/{input['batch_id']}/{input['batch_id']}.json"):
            continue
        all_inputs.append(input.copy())
    print(f"Collected {len(all_inputs)} inputs")

    run_jobs(article_writer, config, all_inputs, keyword_info_pipeline,
             config['n_workers'], config['article_folder'])
    
    # merge keywords JSON files
    all_keywords = []
    for dir in os.listdir(config['article_folder']):
        if os.path.isdir(os.path.join(config['article_folder'], dir)):
            if os.path.exists(os.path.join(config['article_folder'], dir, dir + '.json')):
                with open(os.path.join(config['article_folder'], dir, dir + '.json'), "r", encoding="utf-8") as f:
                    keywords_json = json.load(f)
                for keyword in keywords_json["keyword_info"]:
                    if not isinstance(keyword, dict):
                        print(keyword)
                        print("Error: keyword is not a dict")
                        continue
                    if keyword.get("suitability_score") is not None and isinstance(keyword["suitability_score"], str) and keyword["suitability_score"].isdigit():
                        score = int(keyword["suitability_score"]) 
                    else:
                        score = keyword.get("suitability_score", None)
                    related_articles = keyword.get("top_5_related_keyword_articles")
                    if related_articles is not None and isinstance(related_articles, dict) and len(related_articles.get("item", [])) > 0:
                        if isinstance(related_articles["item"], dict):
                            related_articles = [related_articles["item"]]
                        elif isinstance(related_articles["item"], list):
                            related_articles = [int(item["article_id"]) for item in related_articles["item"] if item.get("article_id") is not None and isinstance(item["article_id"], str)]
                    else:
                        related_articles = []
                        continue
                    if keyword.get("keyword_definition") is None:
                        continue
                    all_keywords.append({
                        "keyword_id": keyword["keyword_id"],
                        "entry_id": keyword["entry_id"],
                        "suitability_score": score,
                        "high_frequency": keyword.get("high_frequency", None),
                        "sample_ratio": keyword.get("sample_ratio", None),
                        "language": keyword["language"],
                        "translations": keyword.get("translations", None),
                        "keyword_title": keyword["keyword_title"],
                        "keyword_card_title": keyword.get("updated_keyword_title", keyword["keyword_title"]),
                        "seo_description": keyword["seo_description"],
                        "keyword_definition": keyword["keyword_definition"],
                        "related_keyword_articles": related_articles,
                    })
    
    print(f"Found {len(all_keywords)} keywords")
    with open(f"{config['output_file']}", "w", encoding="utf-8") as f:
        json.dump(all_keywords, f, ensure_ascii=False, indent=4)
    return 0

if __name__ == "__main__":
    exit(main())
