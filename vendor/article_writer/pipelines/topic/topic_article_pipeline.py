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
        field_name = input["field_name"]
        topic_name = input["topic_name"]
        education_level = input["education_level"]
        style = config.get('style', 'feynman')

        file_path = input["file_path"] + f"/{topic_name.replace(' ', '_')}"
        if not os.path.exists(input["file_path"] + "/topics.csv"):
            with open(input["file_path"] + "/topics.csv", "w", encoding="utf-8") as f:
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

        if os.path.exists(file_path + f"/{topic_name.replace(' ', '_')}.xml") and os.path.exists(file_path + f"/{topic_name.replace(' ', '_')}.json"):
            logger.debug(f"[{threading.current_thread().name}] {topic_name} json and xml files already exists")
            with open(f"{file_path}/{topic_name.replace(' ', '_')}.xml", "r", encoding="utf-8") as f:
                article_xml = f.read()
            with open(f"{file_path}/{topic_name.replace(' ', '_')}.json", "r", encoding="utf-8") as f:
                updated_json = json.load(f)
        else:
            one_sentence_summary = selected_problems_dict.get('summary', '')

            # selected_problems_dict = await add_report_to_problems(selected_problems_dict, article_writer, file_path)
            
            input_schema = prompt.WriteArticleInput
            # write article chapter for "core_concepts", "applications", and "hands_on_practices"
            core_problems = selected_problems_dict.get('what_why', [])
            if core_problems == []:
                logger.error(f"[{threading.current_thread().name}] No core problems found")
                return
            core_inputs = await article_writer.construct_article_chapter_inputs(field_name, topic_name, education_level, one_sentence_summary, core_problems)
            system_prompt = prompt.write_article_core_concepts_prompt(language=config['language'], input_schema=input_schema, style=style)
            _, _, core_concepts = await article_writer.write_article_chapter(core_inputs, config, system_prompt)

            application_problems = selected_problems_dict.get('application', [])
            if application_problems == []:
                logger.error(f"[{threading.current_thread().name}] No application problems found")
                return
            application_inputs = await article_writer.construct_article_chapter_inputs(field_name, topic_name, education_level, one_sentence_summary, application_problems)
            system_prompt = prompt.write_article_applications_prompt(language=config['language'], input_schema=input_schema, style=style)
            _, _, applications = await article_writer.write_article_chapter(application_inputs, config, system_prompt)

            hands_on_practice_problems = selected_problems_dict.get('practice_problems', [])
            if hands_on_practice_problems == []:
                logger.error(f"[{threading.current_thread().name}] No hands-on practice problems found")
                return
            hands_on_inputs = await article_writer.construct_article_chapter_inputs(field_name, topic_name, education_level, one_sentence_summary, hands_on_practice_problems)
            system_prompt = prompt.write_article_hands_on_practices_prompt(language=config['language'], input_schema=input_schema)
            _, _, hands_on_practices = await article_writer.write_article_chapter(hands_on_inputs, config, system_prompt)

            #  write article summary
            article_xml = core_concepts + "\n\n" + applications + "\n\n" + hands_on_practices
            summary_inputs = prompt.ArticleSummaryInput(
                topic_name=topic_name,
                field_name=field_name,
                education_level=education_level,
                main_article=article_xml,
            ).model_dump()
            input_schema = prompt.ArticleSummaryInput
            system_prompt = prompt.article_summary_prompt(language=config['language'], input_schema=input_schema)
            _, _, article_summary = await article_writer.write_article_chapter(summary_inputs, config, system_prompt)

            article_xml = article_summary + "\n\n" + core_concepts + "\n\n" + applications + "\n\n" + hands_on_practices
            with open(f"{file_path}/{topic_name.replace(' ', '_')}_raw.xml", "w", encoding="utf-8") as f:
                f.write(article_xml)

            hands_on_practice_problems = selected_problems_dict.get('practice_problems', [])
            if hands_on_practice_problems == []:
                logger.error(f"[{threading.current_thread().name}] No hands-on practice problems found")
                return
            hands_on_inputs = await article_writer.construct_article_chapter_inputs(
                field_name, topic_name, education_level, one_sentence_summary, hands_on_practice_problems
            )

            article_json = await article_writer.generate_article_json(article_xml, hands_on_inputs, config, input)
            with open(f"{file_path}/{topic_name.replace(' ', '_')}_raw.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(article_json, ensure_ascii=False, indent=2))

            proofread_xml = await article_writer.proofread(article_json, config['language'], 'topic')
            with open(f"{file_path}/{topic_name.replace(' ', '_')}.xml", "w", encoding="utf-8") as f:
                f.write(proofread_xml)
            
            updated_json = await article_writer.smart_merge_proof_read(article_json, proofread_xml)
            if updated_json is None or updated_json.get("quality_score") == "0":
                with open(file_path + "/invalid.csv", "a", encoding="utf-8") as f:
                    f.write(f"{topic_name},{file_path}/{topic_name.replace(' ', '_')}\n")
                return
            with open(f"{file_path}/{topic_name.replace(' ', '_')}.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(updated_json, ensure_ascii=False, indent=4))

        
        if os.path.exists(file_path + f"/{topic_name.replace(' ', '_')}.md"):
            logger.debug(f"[{threading.current_thread().name}] {topic_name} md already exists")
        else:
            article_markdown = await article_writer.generate_article_markdown_from_json(updated_json)
            with open(f"{file_path}/{topic_name.replace(' ', '_')}.md", "w", encoding="utf-8") as f:
                f.write(article_markdown)
        
            with open(input["file_path"] + "/topics.csv", "a", encoding="utf-8") as f:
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
    config = json.load(open("article_writer/configs/articles.json", "r", encoding="utf-8"))

    for job in config.get("jobs", []):
        article_folder = job.get("article_folder")
        source_folder = job.get("source_folder")
        config['article_folder'] = article_folder
        config['source_folder'] = source_folder

        all_inputs = []
        fields = job.get("fields", [])
        # if fields not set in config, find all fields in the provided source folder
        if len(fields) == 0:
            for field_name in os.listdir(source_folder):
                input = {}
                if os.path.isdir(os.path.join(source_folder, field_name)):
                    input['field_name'] = field_name.replace('_', ' ')
                    if 'Undergraduate' in field_name:
                        input['education_level'] = 'undergraduate'
                    elif 'High School' in field_name:
                        input['education_level'] = 'high_school'
                    else:
                        input['education_level'] = 'graduate'
                    fields.append(input.copy())
        print("Found fields: ", len(fields))
        
        for input in fields:
            field_folder = os.path.join(article_folder, input.get("field_name").replace(' ', '_'))
            if input.get("topic_name") is None and os.path.exists(field_folder):
                # get all folders in the field folder
                source_field_folder = os.path.join(source_folder, input.get("field_name").replace(' ', '_'))
                topic_folders = [f for f in os.listdir(source_field_folder) if os.path.isdir(os.path.join(source_field_folder, f))]
                if n_topics_per_field is not None:
                    topic_folders = random.sample(topic_folders, n_topics_per_field)
                for folder in topic_folders:
                    if os.path.exists(os.path.join(field_folder, folder, folder + '.json')):
                        # file already exists
                        continue
                    input["topic_name"] = os.path.basename(folder).replace('_', ' ')
                    all_inputs.append(input.copy())
            else:
                all_inputs.append(input.copy())

        print("Collected inputs: ", len(all_inputs))

        run_jobs(article_writer, config, all_inputs, write_article_pipeline, config['n_workers'], article_folder)
    return 0

if __name__ == "__main__":
    exit(main())
