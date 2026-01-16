from typing import Dict
import os
import json
import threading
import dotenv
from datetime import datetime
import random

from article_writer.agents.prompts import prompt
from article_writer.utils.logging_config import setup_logging
from article_writer.utils.xml_utils import xml_to_dict_with_root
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

async def add_report_to_problems(selected_problems_dict, article_writer, file_path):
    # add report to problems
    for key in ['what_why', 'application', 'practice_problems']:
        problems = selected_problems_dict.get(key, [])
        if problems == []:
            logger.error(f"[{threading.current_thread().name}] No {key} problems found")
            return
        
        # construct the report-id map from LLM response
        report_map = {}
        try:
            # Extract only the problem content for LLM input
            problems_input = []
            # map problem_id to LLM id to make instruction following better 
            id_4_problem_id = {}
            for i, problem in enumerate(problems):
                # make sure field names here align with ANALYZE_PROBLEMS_PROMPT in prompt
                problem_entry = {
                    'id': str(i+1),  # 1-based indexing for LLM
                    'problem': problem.get('problem', '')
                }
                id_4_problem_id[problem.get('problem_id')] = problem_entry['id']
                problems_input.append(problem_entry)

            _, _, problem_reports = await article_writer.analyze_problems(problems_input)
            if problem_reports is None:
                logger.error(f"[{threading.current_thread().name}] analyze_problems returned problem_reports None")
            else:
                problem_reports_dict = xml_to_dict_with_root(problem_reports)["problems"]

            # extract report from problem_reports
            if (
                isinstance(problem_reports_dict, dict)
                and 'problem' in problem_reports_dict
                and isinstance(problem_reports_dict.get('problem'), list)
            ):
                for item in problem_reports_dict.get('problem', []):
                    id = item.get('id')
                    report = item.get('report')
                    if id and report:
                        if not isinstance(report, str):
                            # try to fix malformed LLM response
                            logger.warning(f"[{threading.current_thread().name}] Malformed report returned: attempt to fix")
                            if isinstance(report, dict) and '#text' in report.keys() and isinstance(report['#text'], str):
                                report = report['#text']
                                logger.warning(f"[{threading.current_thread().name}] Malformed report returned: sucessfully fixed")
                            else:
                                logger.error(f"[{threading.current_thread().name}] Malformed report returned: {report}")
                        report_map[id] = report
                    else:
                        logger.error(f"[{threading.current_thread().name}] Missing required field: id and report needed!")
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error generating problem reports: {e}")

        # add report to problems
        for problem in selected_problems_dict.get(key, []):
            problem_id = problem.get('problem_id')
            report = report_map.get(id_4_problem_id.get(problem_id), None)
            if report is None:
                problem['report'] = ''
                continue
            problem['report'] = report
    
    with open(f"{file_path}/selected_problems_with_report.json", "w", encoding="utf-8") as f:
        f.write(json.dumps(selected_problems_dict, ensure_ascii=False, indent=4))
            
    return selected_problems_dict

async def write_article_pipeline(article_writer: WriterAgent, config: Dict, input: Dict):
    try:
        keyword = input["keyword"]
        style = config.get('style', 'feynman')
        
        file_path = input["file_path"] + f"/{keyword.replace(' ', '_')}"
        if not os.path.exists(input["file_path"] + "/keywords.csv"):
            with open(input["file_path"] + "/keywords.csv", "w", encoding="utf-8") as f:
                f.write(f"keyword,file_path\n")
        if not os.path.exists(file_path):
            os.makedirs(file_path)
        
        selected_problems_dict = None
        source_file_path = os.path.join(config['source_folder'], keyword.replace(' ', '_'))
        if os.path.exists(source_file_path + f"/selected_problems.json"):
            with open(f"{source_file_path}/selected_problems.json", "r", encoding="utf-8") as f:
                selected_problems_dict = json.load(f)
        else:
            logger.error(f"[{threading.current_thread().name}] {keyword} selected_problems.json not found")
            return

        if os.path.exists(file_path + f"/{keyword.replace(' ', '_')}.json"):
            logger.debug(f"[{threading.current_thread().name}] {keyword} json files already exists")
            with open(f"{file_path}/{keyword.replace(' ', '_')}.json", "r", encoding="utf-8") as f:
                updated_json = json.load(f)
        else:
            one_sentence_summary = selected_problems_dict.get('summary', '')

            # selected_problems_dict = await add_report_to_problems(selected_problems_dict, article_writer, file_path)
            
            input_schema = prompt.WriteKeywordArticleInput
            # write article chapter for "core_concepts", "applications", and "hands_on_practices"
            core_problems = selected_problems_dict.get('what_why', [])
            if len(core_problems) < 5:
                logger.error(f"[{threading.current_thread().name}] {keyword} less than 5 core problems found")
                return
            application_problems = selected_problems_dict.get('application', [])
            if len(application_problems) < 5:
                logger.error(f"[{threading.current_thread().name}] {keyword} less than 5 application problems found")
                return
            
            core_inputs = await article_writer.construct_keyword_chapter_inputs(keyword, one_sentence_summary, core_problems)
            system_prompt = prompt.write_article_core_concepts_prompt(language=config['language'], input_schema=input_schema, style=style)
            _, _, core_concepts = await article_writer.write_article_chapter(core_inputs, config, system_prompt)

            application_inputs = await article_writer.construct_keyword_chapter_inputs(keyword, one_sentence_summary, application_problems)
            system_prompt = prompt.write_article_applications_prompt(language=config['language'], input_schema=input_schema, style=style)
            _, _, applications = await article_writer.write_article_chapter(application_inputs, config, system_prompt)

            #  write article summary
            article_xml = core_concepts + "\n\n" + applications
            summary_inputs = prompt.KeywordArticleSummaryInput(
                keyword=keyword,
                main_article=article_xml,
            ).model_dump()
            input_schema = prompt.KeywordArticleSummaryInput
            system_prompt = prompt.article_summary_prompt(language=config['language'], input_schema=input_schema, has_hands_on_practices=False)
            _, _, article_summary = await article_writer.write_article_chapter(summary_inputs, config, system_prompt)

            article_xml = article_summary + "\n\n" + core_concepts + "\n\n" + applications
            with open(f"{file_path}/{keyword.replace(' ', '_')}_raw.xml", "w", encoding="utf-8") as f:
                f.write(article_xml)

            article_json = await article_writer.generate_article_json(article_xml, None, config, input)
            with open(f"{file_path}/{keyword.replace(' ', '_')}_raw.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(article_json, ensure_ascii=False, indent=2))
            
            proofread_xml = await article_writer.proofread(article_json, config['language'], 'keyword')
            with open(f"{file_path}/{keyword.replace(' ', '_')}.xml", "w", encoding="utf-8") as f:
                f.write(proofread_xml)
            updated_json = await article_writer.smart_merge_proof_read(article_json, proofread_xml)
            if updated_json is None or updated_json.get("quality_score") == "0":
                with open(file_path + "/invalid.csv", "a", encoding="utf-8") as f:
                    f.write(f"{keyword},{file_path}/{keyword.replace(' ', '_')}\n")
                return
            with open(f"{file_path}/{keyword.replace(' ', '_')}.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(updated_json, ensure_ascii=False, indent=4))
        
        
        if os.path.exists(file_path + f"/{keyword.replace(' ', '_')}.md"):
            logger.debug(f"[{threading.current_thread().name}] {keyword} md already exists")
        else:
            article_markdown = await article_writer.generate_article_markdown_from_json(updated_json)
            with open(f"{file_path}/{keyword.replace(' ', '_')}.md", "w", encoding="utf-8") as f:
                f.write(article_markdown)
        
            with open(input["file_path"] + "/keywords.csv", "a", encoding="utf-8") as f:
                f.write(f"{keyword},{file_path}/{keyword.replace(' ', '_')}\n")
        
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
    config = json.load(open("article_writer/configs/keyword_articles.json", "r", encoding="utf-8"))
    keywords_file = config["keywords_file"]
    with open(keywords_file, "r", encoding="utf-8") as f:
        keywords = json.load(f)

    all_inputs = []
    for input in keywords['keywords']:
        input["file_path"] = config["article_folder"] + f"/{input['keyword'].replace(' ', '_')}"
        if os.path.exists(input["file_path"] + f"/{input['keyword'].replace(' ', '_')}.json"):
            continue
        all_inputs.append(input.copy())

    run_jobs(article_writer, config, all_inputs, write_article_pipeline, config['n_workers'], config['article_folder'])
    return 0

if __name__ == "__main__":
    exit(main())
