from typing import Dict, List
import os
import json
import threading
import dotenv
from datetime import datetime
import asyncio

from article_writer.utils.logging_config import setup_logging
from article_writer.agents.insert_link import InsertLink
from article_writer.scheduler import run_jobs

dotenv.load_dotenv(override=True) 

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"article_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

async def article_insert_link_pipeline(insert_link_agent: InsertLink, config: Dict, input: Dict):
    try:

        source_file_path = os.path.join(input["source_folder"], input["relative_path"])
        target_file_path = os.path.join(input["target_folder"], input["relative_path"])

        if not os.path.exists(input["target_folder"] + "/articles.csv"):
            with open(input["target_folder"] + "/articles.csv", "w", encoding="utf-8") as f:
                f.write(f"article_name,file_path\n")
        if not os.path.exists('/'.join(target_file_path.split('/')[:-1])):
            os.makedirs('/'.join(target_file_path.split('/')[:-1]))

        if not os.path.exists(source_file_path):
            logger.error(f"[{threading.current_thread().name}] Source file not found: {source_file_path}")
            return
        else:
            with open(source_file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            data["file_name"] = input["file_name"]
        
        if os.path.exists(target_file_path):
            logger.error(f"[{threading.current_thread().name}] Target file already exists: {target_file_path}")
            return
        else:
            updated_data = await insert_link_agent.process_json_file(data, config)

            if updated_data is not None:
                with open(target_file_path, "w", encoding="utf-8") as f:
                    json.dump(updated_data, f, ensure_ascii=False, indent=4)
                
                with open(input["target_folder"] + "/articles.csv", "a", encoding="utf-8") as f:
                    f.write(f"{input['relative_path'].split('/')[-1].split('.')[0]},{target_file_path}\n")

    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error inserting link: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return
    return

async def collect_statistics_pipeline(insert_link_agent: InsertLink, config: Dict, input: Dict, keyword_frequency: Dict):
    try:

        source_file_path = os.path.join(input["source_folder"], input["relative_path"])
        target_file_path = os.path.join(input["target_folder"], input["relative_path"])

        # create target folder if not exists
        if not os.path.exists(input["target_folder"]):
            os.makedirs(input["target_folder"])

        if not os.path.exists(input["target_folder"] + "/articles.csv"):
            with open(input["target_folder"] + "/articles.csv", "w", encoding="utf-8") as f:
                f.write(f"article_name,file_path\n")
        if not os.path.exists('/'.join(target_file_path.split('/')[:-1])):
            os.makedirs('/'.join(target_file_path.split('/')[:-1]))

        if not os.path.exists(source_file_path):
            logger.error(f"[{threading.current_thread().name}] Source file not found: {source_file_path}")
            return keyword_frequency
        else:
            with open(source_file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            data["file_name"] = input["file_name"]
        new_keyword_frequency = await insert_link_agent.collect_statistics(data, config)
        for keyword, frequency in new_keyword_frequency.items():
            keyword_frequency[keyword] = keyword_frequency.get(keyword, 0) + frequency
        return keyword_frequency
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error inserting link: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return keyword_frequency


def main():
    config = json.load(open("article_writer/configs/article_insert_link.json", "r", encoding="utf-8"))
    keywords_file = config['keywords_file']
    keywords_data = []
    with open(keywords_file, "r", encoding="utf-8") as f:
        keywords_data.extend(json.load(f))
    keywords_data = [k for k in keywords_data if isinstance(k, dict)]
    print(f"Loaded {len(keywords_data)} keywords from {keywords_file}")

    insert_link_agent = InsertLink(keywords_data, link_format="new_keyword")

    all_inputs = []
    for file in config["files"]:
        if file['source_folder'] is not None and 'keyword' in file['source_folder']:
            for dir in os.listdir(file["source_folder"]):
                if dir.startswith('.'):
                    continue
                if dir.endswith('.json') or dir.endswith('.md') or dir.endswith('.csv'):
                    continue

                if os.path.exists(os.path.join(file["source_folder"], dir, dir + '.json')):
                    input = {}
                    input["file_name"] = dir
                    input["relative_path"] = dir + '/' + dir + '.json'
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
                        input["relative_path"] = os.path.join(dir, subdir, subdir + '.json')
                        input["source_folder"] = file["source_folder"]
                        input["target_folder"] = file["target_folder"]
                        all_inputs.append(input.copy())
    print("Collected inputs: ", len(all_inputs))

    run_jobs(insert_link_agent, config, all_inputs, article_insert_link_pipeline, config['n_workers'], None)
    return 0


def main_test():
    config = json.load(open("article_writer/configs/article_insert_link_test.json", "r", encoding="utf-8"))
    keywords_file = config['keywords_file']
    insert_link_agent = InsertLink(keywords_file)
    all_inputs = config['files']
    for file in all_inputs:
        for dir in os.listdir(file["source_folder"]):
            input = {}
            input["file_name"] = dir
            input["relative_path"] = os.path.join(dir, dir + '.json')
            input["source_folder"] = file["source_folder"]
            input["target_folder"] = file["target_folder"]
            asyncio.run(article_insert_link_pipeline(insert_link_agent, config, input))
    return 0

def merge_keywords_file(keywords_file_list: List[str]) -> str:
    keywords_file = []
    for file in keywords_file_list:
        with open(file, "r", encoding="utf-8") as f:
            keywords_file.extend(json.load(f))
    with open(keywords_file_list[0].replace('old', 'new'), "w", encoding="utf-8") as f:
        json.dump(keywords_file, f, ensure_ascii=False, indent=4)
    return keywords_file_list[0].replace('old', 'new')


def collect_statistics(file_type: str):
    config = json.load(open("article_writer/configs/article_insert_link.json", "r", encoding="utf-8"))
    if 'keywords_file' in config:
        keywords_file = config['keywords_file']
    with open(keywords_file, 'r', encoding='utf-8') as f:
        keyword_data = json.load(f)
    insert_link_agent = InsertLink(keyword_data)
    keyword_frequency = {}

    for file in config[f'{file_type}_files']:
        if file['source_folder'] is not None and 'keyword' in file['source_folder']:
            for dir in os.listdir(file["source_folder"]):
                if dir.startswith('.'):
                    continue
                if dir.endswith('.json') or dir.endswith('.md') or dir.endswith('.csv'):
                    continue

                if os.path.exists(os.path.join(file["source_folder"], dir, dir + '.json')):
                    input = {}
                    input["file_name"] = dir
                    input["relative_path"] = dir + '/' + dir + '.json'
                    input["source_folder"] = file["source_folder"]
                    input["target_folder"] = file["target_folder"]
                    # collect statistics, get returned value
                    keyword_frequency = asyncio.run(collect_statistics_pipeline(insert_link_agent, config, input, keyword_frequency))
 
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
                        input["relative_path"] = os.path.join(dir, subdir, subdir + '.json')
                        input["source_folder"] = file["source_folder"]
                        input["target_folder"] = file["target_folder"]
                        # collect statistics, get returned value
                        keyword_frequency = asyncio.run(collect_statistics_pipeline(insert_link_agent, config, input, keyword_frequency))

    keyword_frequency = sorted(keyword_frequency.items(), key=lambda x: x[1], reverse=True)
    keyword_frequency = {k: v for k, v in keyword_frequency}
    with open(config[f'{file_type}_output_file'], "w", encoding="utf-8") as f:
        json.dump(keyword_frequency, f, ensure_ascii=False, indent=4)
    return 0

def merge_statistics():
    config = json.load(open("article_writer/configs/article_insert_link.json", "r", encoding="utf-8"))
    language = config['language']
    file_1 = config[f'topic_output_file']
    file_2 = config[f'keyword_output_file']
    with open(file_1, "r", encoding="utf-8") as f:
        data_1 = json.load(f)
    with open(file_2, "r", encoding="utf-8") as f:
        data_2 = json.load(f)
    for keyword, frequency in data_2.items():
        data_1[keyword] = data_1.get(keyword, 0) + frequency
    
    total_count = sum(data_1.values())
    data_1 = sorted(data_1.items(), key=lambda x: x[1], reverse=True)
    import pandas as pd
    df = pd.DataFrame(data_1, columns=["keyword", "frequency"])
    df["cumulative_frequency"] = df["frequency"].cumsum()
    df["cumulative_frequency_ratio"] = df["cumulative_frequency"] / total_count

    df['high_frequency'] = df.index < 500
    print(df['cumulative_frequency_ratio'][499])
    df.loc[:5000, 'sample_ratio'] = 0.5
    df.loc[5000:, 'sample_ratio'] = 1.0
    print(df['cumulative_frequency_ratio'][4999])
    keyword_frequency_map = {
        r['keyword'].lower().replace('_', ' '): {
            'frequency': r['frequency'],
            'high_frequency': r['high_frequency'],
            'sample_ratio': r['sample_ratio']
        }
        for _, r in df.iterrows()
    }
    print(f"Loaded {len(keyword_frequency_map)} keywords")

    all_keywords_file = config['keywords_file']
    with open(all_keywords_file, "r", encoding="utf-8") as f:
        all_keywords = json.load(f)
    print(f"Loaded {len(all_keywords)} keywords")
    count = 0
    total_count = len(all_keywords)
    for item in all_keywords:
        try:
            keyword = item['keyword'].lower().replace('_', ' ')
            
            if keyword in keyword_frequency_map:
                item['high_frequency'] = keyword_frequency_map[keyword]['high_frequency']
                item['sample_ratio'] = keyword_frequency_map[keyword]['sample_ratio']
                count += 1
        except Exception as e:
            print("Error in processing keywords: ", item)
            import traceback
            traceback.print_exc()
            continue
    print(f"Processed {count} / {total_count} keywords")
    with open(all_keywords_file, "w", encoding="utf-8") as f:
        json.dump(all_keywords, f, ensure_ascii=False, indent=4)
    return 0

if __name__ == "__main__":
    # collect_statistics("topic")
    # collect_statistics("keyword")
    # exit(merge_statistics())
    exit(main())
    # exit(main_test())
