from typing import Dict
import os
import json
import threading
import dotenv
from datetime import datetime
from pathlib import Path

from article_writer.utils.logging_config import setup_logging
from article_writer.utils.xml_utils import dict_to_xml
from article_writer.agents.writer_agent import WriterAgent, LANGUAGE_CODE_MAP
from article_writer.scheduler import run_jobs

dotenv.load_dotenv(override=True)

# Reverse the language code map: code -> language name
CODE_TO_LANGUAGE = {v: k for k, v in LANGUAGE_CODE_MAP.items()}

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"article_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

async def proofread_article_pipeline(article_writer: WriterAgent, config: Dict, input: Dict):
    try:
        # Create keywords.csv if it doesn't exist
        keywords_csv_path = os.path.join(input['target_folder'], "valid_articles.csv")
        if not os.path.exists(keywords_csv_path):
            with open(keywords_csv_path, "w", encoding="utf-8") as f:
                f.write("file_name,file_path\n")
        invalid_csv_path = os.path.join(input['target_folder'], "invalid.csv")
        if not os.path.exists(invalid_csv_path):
            with open(invalid_csv_path, "w", encoding="utf-8") as f:
                f.write("file_name,file_path\n")

        file_name = input["file_name"]
        # Source file path (raw articles)
        source_file_path = os.path.join(input['source_folder'], file_name.replace(' ', '_'))

        # Target file path (proofread article)
        target_file_path = os.path.join(input['target_folder'], file_name.replace(' ', '_'))

        # Find the JSON file in source directory 
        source_json_file = None
        if os.path.exists(source_file_path):
            json_files = [f for f in os.listdir(source_file_path) if f.endswith('.json') and f != "selected_problems.json"]
            if len(json_files) == 1:
                source_json_file = os.path.join(source_file_path, json_files[0])
            else:
                logger.warning(f"[{threading.current_thread().name}] zero/multiple JSON files: skipped processsing")
                return

        # Use the same base filename as source JSON for all target files
        source_json_basename = os.path.splitext(os.path.basename(source_json_file))[0]
        source_md_file = os.path.join(source_file_path, f"{source_json_basename}.md")

        target_md_file   = os.path.join(target_file_path, f"{source_json_basename}.md")
        target_xml_file  = os.path.join(target_file_path, f"{source_json_basename}.xml")
        target_json_file = os.path.join(target_file_path, f"{source_json_basename}.json")
    
        try:
            with open(source_json_file, "r", encoding="utf-8") as f:
                raw_json_data = json.load(f)
            
            # Generate source markdown from raw data: FOR TESTING and PROOFREADING
            if not os.path.exists(source_md_file):
                source_md = await article_writer.generate_article_markdown_from_json(raw_json_data)
                with open(source_md_file, "w", encoding="utf-8") as f:
                    f.write(source_md)
                logger.debug(f"[{threading.current_thread().name}] {file_name} source markdown generated")

        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error reading JSON file {source_json_file}: {e}")
            return

        # Proofread XML file
        if os.path.exists(target_xml_file):
            logger.debug(f"[{threading.current_thread().name}] {file_name} XML already exists, loading existing file")
            return
        else:
            # LLM Polished XML Content
            article_xml = await article_writer.proofread(raw_json_data, CODE_TO_LANGUAGE[raw_json_data["language"]], config["article_type"])

            if article_xml is None:
                logger.error(f"[{threading.current_thread().name}] Proofread failed for {file_name}")
                return

            # Smart merge: Extract inner dict and update raw_json_data
            updated_json_data = await article_writer.smart_merge_proof_read(raw_json_data, article_xml)
            if not os.path.exists(target_file_path):
                os.makedirs(target_file_path)
            if updated_json_data is None or updated_json_data.get("quality_score") == "0":
                with open(target_file_path + '/invalid.xml', "w", encoding="utf-8") as f:
                    f.write(article_xml)
                with open(invalid_csv_path, "a", encoding="utf-8") as f:
                    f.write(f"{file_name},{target_file_path}/{source_json_basename}\n")
            else:
                with open(target_json_file, "w", encoding="utf-8") as f:
                    json.dump(updated_json_data, f, indent=2, ensure_ascii=False)
                logger.debug(f"[{threading.current_thread().name}] Updated JSON saved to {target_json_file}")

                # Convert merged data back to XML and save
                merged_xml = dict_to_xml(updated_json_data, root_tag="article", pretty_print=True)
                with open(target_xml_file, "w", encoding="utf-8") as f:
                    f.write(merged_xml)
                logger.debug(f"[{threading.current_thread().name}] {file_name} XML saved with merged data")

                with open(target_md_file, "w", encoding="utf-8") as f:
                    updated_md = await article_writer.generate_article_markdown_from_json(updated_json_data)
                    f.write(updated_md)
                logger.debug(f"[{threading.current_thread().name}] {file_name} Markdown generated")

                # After files created, write article with non-zero score to csv destination
                logger.debug(f"[{threading.current_thread().name}] {file_name} recorded in keywords.csv")
                with open(keywords_csv_path, "a", encoding="utf-8") as f:
                    f.write(f"{file_name},{target_file_path}/{source_json_basename}\n")

    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error translating article: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return
    return


def main():
    article_writer = WriterAgent()
    config = json.load(open("article_writer/configs/keyword_proofread.json", "r", encoding="utf-8"))
    # config = json.load(open("article_writer/configs/topic_article_proofread.json", "r", encoding="utf-8"))

    all_inputs = []
    for file in config["files"]:
        # topic articles
        if file['source_folder'] is not None and 'keyword' in file['source_folder']:
            for dir in os.listdir(file["source_folder"]):
                if dir.startswith('.'):
                    continue
                if dir.endswith('.json') or dir.endswith('.md') or dir.endswith('.csv'):
                    continue

                if os.path.exists(os.path.join(file["source_folder"], dir, dir + '.json')):
                    input = {}
                    input["file_name"] = dir
                    input["source_folder"] = file["source_folder"]
                    input["target_folder"] = file["target_folder"]
                    all_inputs.append(input.copy())
 
        if file['source_folder'] is not None and 'keyword' not in file['source_folder']:
            for dir in os.listdir(file["source_folder"]):
                if dir.startswith('.'):
                    continue
                if dir.endswith('.json') or dir.endswith('.md') or dir.endswith('.csv'):
                    continue
                for subdir in os.listdir(os.path.join(file["source_folder"], dir)):
                    if subdir.startswith('.'):
                        continue
                    if subdir.endswith('.json') or subdir.endswith('.md') or subdir.endswith('.csv'):
                        continue
                    if os.path.exists(os.path.join(file["source_folder"], dir, subdir, subdir + '.json')):
                        input = {}
                        input["file_name"] = subdir
                        input["source_folder"] = file["source_folder"] + '/' + dir
                        input["target_folder"] = file["target_folder"] + '/' + dir
                        all_inputs.append(input.copy())
    print("Collected inputs: ", len(all_inputs))
    run_jobs(article_writer, config, all_inputs, proofread_article_pipeline, config['n_workers'], None)
    return 0

if __name__ == "__main__":
    exit(main())
