import litellm
import json
from typing import List, Dict, Optional
import threading
import dotenv
import re
import logging

from article_writer.utils.xml_utils import xml_to_dict_with_root, remove_xml_wrapper, dict_to_xml
from article_writer.utils.logging_config import get_logger
import article_writer.agents.prompts.prompt as prompt
import article_writer.agents.schema as schema

dotenv.load_dotenv(override=True) 

logger = get_logger(__name__)
logger.setLevel(logging.INFO)

litellm_logger = get_logger("LiteLLM")
litellm_logger.setLevel(logging.WARNING)

opensearch_logger = get_logger("opensearch")
opensearch_logger.setLevel(logging.WARNING)

LANGUAGE_CODE_MAP = {
    "Chinese": "zh-CN",
    "English": "en-US",
}

STYLE_CODE_MAP = {
    "Feynman_gemini-2.5-pro": "Feynman",
    "Feynman_keyword_gemini-2.5-pro": "Feynman",
    "Hardcore_gemini-2.5-pro": "Hardcore",
    "Hardcore_keyword_gemini-2.5-pro": "Hardcore",
}

class WriterAgent:
    def __init__(self):
        # add your own model here
        self.model_gemini_2_5_flash = "litellm_proxy/gemini-2.5-flash"
        self.model_gemini_2_5_pro = "litellm_proxy/gemini-2.5-pro"
        self.model_gemini_3_pro = "litellm_proxy/gemini-3-pro-preview"
        self.model_doubao = "volcengine/ep-20251119105202-b4qsq"
        # self.model_gemini_2_5_pro = "openrouter/google/gemini-2.5-pro"
        self.model_kwargs = {}

    async def translate_keywords(self, content: str, language: str):
        user_prompt = f"This is the content to be translated: ```json\n{content}\n```."
        user_prompt += f"Translate the content into: {language}."
        system_prompt = prompt.TRANSLATE_KEYWORDS_PROMPT
        try:
            response = await litellm.acompletion(
                model=self.model_gemini_2_5_pro,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            content = remove_xml_wrapper(content)
        except Exception as e:
            logger.error(
                f"[{threading.current_thread().name}] Error translating: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return
        return content


    async def extract_entry_info(self, content: str):
        user_prompt = f"This is the content to be extracted: ```json\n{content}\n```."
        user_prompt += "Extract the entry info from the content."
        system_prompt = prompt.EXTRACT_ENTRY_INFO_PROMPT
        try:
            response = await litellm.acompletion(
                model=self.model_gemini_2_5_pro,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            content = remove_xml_wrapper(content)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error extracting entry info: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return
        return content
    
    async def extract_keyword_info(self, content: str):
        user_prompt = f"This is the content to be extracted: ```json\n{content}\n```."
        user_prompt += "Extract the keyword info from the content."
        system_prompt = prompt.EXTRACT_KEYWORD_INFO_PROMPT
        try:
            response = await litellm.acompletion(
                model=self.model_gemini_2_5_pro,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            content = remove_xml_wrapper(content)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error extracting keyword info: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return
        return content

    async def extract_tool_keywords(self, inputs: Dict) -> List[str]:
        """Extract keywords from tool information using LLM."""
        system_prompt = prompt.extract_tool_keywords_prompt()
        user_prompt = json.dumps(inputs, ensure_ascii=False)
        try:
            response = await litellm.acompletion(
                model=self.model_gemini_2_5_flash,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            # Remove markdown code blocks if present
            content = content.strip()
            if content.startswith("```"):
                lines = content.split("\n")
                content = "\n".join(lines[1:-1]) if len(lines) > 2 else content
            # Parse JSON
            keywords_output = prompt.ExtractToolKeywordsOutput.model_validate_json(content)
            return keywords_output.keywords
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error extracting tool keywords: {e}")
            if 'response' in locals() and response:
                try:
                    logger.error(response['choices'][0]['message']['content'])
                except:
                    logger.error(response)
            return []

    async def generate_tool_description(self, inputs: Dict):
        """Generate an enhanced tool description using LLM. Returns XML with description, tool_profile, page_summary, and keypoints."""
        system_prompt = prompt.write_tool_description_prompt(prompt.WriteToolDescriptionInput)
        user_prompt = json.dumps(inputs, ensure_ascii=False)
        try:
            response = await litellm.acompletion(
                model=self.model_gemini_3_pro,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            # Remove any markdown code blocks if present (e.g., ```xml ... ```)
            content = content.strip()
            if content.startswith("```"):
                lines = content.split("\n")
                # Remove first line (```xml or ```) and last line (```)
                content = "\n".join(lines[1:-1]) if len(lines) > 2 else content
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error generating tool description: {e}")
            if 'response' in locals() and response:
                try:
                    logger.error(response['choices'][0]['message']['content'])
                except:
                    logger.error(response)
            return None
        return content

    async def generate_index_tag_descriptions_batch(self, inputs: Dict):
        """Generate descriptions for multiple domains/subdomains/tags using LLM. Returns XML with descriptions."""
        system_prompt = prompt.generate_index_tag_descriptions_batch_prompt()
        user_prompt = json.dumps(inputs, ensure_ascii=False)
        try:
            response = await litellm.acompletion(
                model=self.model_gemini_3_pro,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            # Remove any markdown code blocks if present (e.g., ```xml ... ```)
            content = content.strip()
            if content.startswith("```"):
                lines = content.split("\n")
                # Remove first line (```xml or ```) and last line (```)
                content = "\n".join(lines[1:-1]) if len(lines) > 2 else content
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error generating index tag descriptions batch: {e}")
            if 'response' in locals() and response:
                try:
                    logger.error(response['choices'][0]['message']['content'])
                except:
                    logger.error(response)
            return None
        return content

    async def translate(self, content: str, language: str, model: str = "gemini-2.5-pro"):
        user_prompt = f"This is the content to be translated: ```xml\n{content}\n```."
        user_prompt += f"Translate the content into: {language}."
        system_prompt = prompt.TRANSLATOR_PROMPT
        try:
            response = await litellm.acompletion(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            content = remove_xml_wrapper(content)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error translating: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return
        return content
    

    async def add_problems_to_chapter(self, chapter: Dict, inputs: Dict, config: Dict):
        problem_details_dict = {problem.get('problem_id'): problem for problem in inputs.get('problems', [])}
        modified_chapter = []
        for problem in chapter['problem']:
            problem_id = problem.get('id')
            try:
                problem_detail = problem_details_dict.get(problem_id)
                if problem_detail is None:
                    logger.error(f"[{threading.current_thread().name}] Problem {problem_id} not found.")
                    continue

                # translate into specific language
                if config.get('language', 'English') != 'English':
                    problem_detail_str = ""
                    problem_detail_str += f"<problem>{problem_detail.get('problem')}</problem>\n"
                    problem_detail_str += f"<solution>{problem_detail.get('solutions').get('solution')}</solution>\n"
                    problem_detail_str += f"<answer>{problem_detail.get('solutions').get('answer')}</answer>\n"

                    tranlation = await self.translate(problem_detail_str, config['language'])
                    tranlation = f"<problems>{tranlation}</problems>"
                    translation = xml_to_dict_with_root(tranlation)["problems"]
                    if (
                        isinstance(translation, dict)
                        and 'problem' in translation and isinstance(translation.get('problem'), str)
                        and 'solution' in translation and isinstance(translation.get('solution'), str)
                        and 'answer' in translation and isinstance(translation.get('answer'), str)
                    ):
                        problem.update(translation)
                        modified_chapter.append(problem)
                    else:
                        if all(key in translation for key in ['problem', 'solution', 'answer']):
                            # Try to fix the common case where translation[key] is a dict with translation in #text field
                            translation_fix = {}
                            all_keys_fixed = True
                            logger.warning(f"[{threading.current_thread().name}] Malformed translation returned: attempt to fix")
                            for key in ['problem', 'solution', 'answer']:
                                if isinstance(translation[key], str):
                                    translation_fix[key] = translation[key]
                                elif (isinstance(translation[key], dict)
                                      and '#text' in translation[key]
                                      and isinstance(translation[key]['#text'], str)):
                                    translation_fix[key] = translation[key]['#text']
                                else:
                                    all_keys_fixed = False
                                    break

                            if all_keys_fixed:
                                problem.update(translation_fix)
                                modified_chapter.append(problem)
                                logger.warning(f"[{threading.current_thread().name}] Malformed translation returned: sucessfully fixed")
                            else:
                                logger.error(f"[{threading.current_thread().name}] Cannot fix translation format: {translation}")
                        else:
                            logger.error(f"[{threading.current_thread().name}] Missing required keys in translation: {translation}")
                else:
                    problem.update({
                        'problem': problem_detail.get('problem'),
                        'solution': problem_detail.get('solutions').get('solution'),
                        'answer': problem_detail.get('solutions').get('answer'),
                    })
                    modified_chapter.append(problem)
            except Exception as e:
                logger.error(f"[{threading.current_thread().name}] Error adding problem to article: {e}")
        return modified_chapter
    
    async def construct_article_chapter_inputs(
        self, field_name: str, topic_name: str, education_level: str, one_sentence_summary: str, problems: List[str]
    ):
        try:
            problems = [schema.ProblemDetails.from_dict(problem) for problem in problems]
            inputs = prompt.WriteArticleInput(
                field_name=field_name,
                topic_name=topic_name,
                education_level=education_level,
                one_sentence_summary=one_sentence_summary,
                problems=problems,
            ).model_dump()
            return inputs
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error constructing article chapter inputs: {e}")
            return None

    async def construct_keyword_chapter_inputs(
        self, keyword: str, one_sentence_summary: str, problems: List[str]
    ):
        try:
            problems = [schema.ProblemDetails.from_dict(problem) for problem in problems]
            inputs = prompt.WriteKeywordArticleInput(
                keyword=keyword,
                one_sentence_summary=one_sentence_summary,
                problems=problems,
            ).model_dump()
            return inputs
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error constructing keyword chapter inputs: {e}")
            return None

    async def analyze_problems(self, problems: List[Dict]):
        system_prompt = prompt.ANALYZE_PROBLEMS_PROMPT
        user_prompt = json.dumps(problems, ensure_ascii=False)
        model = self.model_gemini_2_5_pro

        try:
            response = await litellm.acompletion(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            content = remove_xml_wrapper(content)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error analyzing problems: {e}")
            if 'response' in locals() and response:
                try: 
                    logger.error(response['choices'][0]['message']['content'])
                except:
                    logger.error(response)
            else:
                logger.error("response not assigned due to litellm.acompletion failure")
            return system_prompt, user_prompt, None
        return system_prompt, user_prompt, content
    
    async def write_article_chapter(self, inputs: Dict, config: Dict, system_prompt: str):
        system_prompt = system_prompt + f"\nIMPORTANT: Write this article in {config.get('language', 'English')}."
        user_prompt = json.dumps(inputs, ensure_ascii=False)
        if config.get("report_model") == "gemini-2.5-pro":
            model = self.model_gemini_2_5_pro
        elif config.get("report_model") == "gemini-3-pro-preview":
            model = self.model_gemini_3_pro
        elif config.get("report_model") == "doubao":
            model = self.model_doubao
        else:
            model = self.model_gemini_2_5_flash

        try:
            response = await litellm.acompletion(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            article = response['choices'][0]['message']['content']
            article = remove_xml_wrapper(article)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error writing article: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return system_prompt, user_prompt, None
        return system_prompt, user_prompt, article

    
    async def write_field_summary(self, inputs: prompt.WriteFieldSummaryInput, config: Dict):
        input_schema = prompt.WriteFieldSummaryInput
        system_prompt = prompt.write_field_summary_prompt(language=config.get('language', 'English'), input_schema=input_schema)
        system_prompt = system_prompt + f"\nWrite this article in {config.get('language', 'English')}."
        user_prompt = json.dumps(inputs.model_dump(), ensure_ascii=False)
        if config.get("report_model") == "gemini-2.5-pro":
            model = self.model_gemini_2_5_pro
        elif config.get("report_model") == "gemini-3-pro-preview":
            model = self.model_gemini_3_pro
        elif config.get("report_model") == "doubao":
            model = self.model_doubao
        else:
            model = self.model_gemini_2_5_flash
        try:
            response = await litellm.acompletion(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            summary = response['choices'][0]['message']['content']
            summary = remove_xml_wrapper(summary)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error writing field summary: {e}")
            logger.error(response['choices'][0]['message']['content'])
            return system_prompt, user_prompt, None
        return system_prompt, user_prompt, summary
    
    async def generate_article_json(self, article: str, hands_on_inputs: Dict, config: Dict, inputs: Dict) -> str:
        # add <article> and </article> wrapper if not present
        if not (article.startswith("<article>") and article.endswith("</article>")):
            article = "<article>" + article + "</article>"
        article_dict = xml_to_dict_with_root(article)["article"]

        hands_on_practices_dict = None
        if article_dict.get("hands_on_practices") is not None:
            hands_on_practices_dict = await self.add_problems_to_chapter(article_dict['hands_on_practices'], hands_on_inputs, config)
            article_dict['hands_on_practices'] = json.dumps(hands_on_practices_dict, ensure_ascii=False, indent=4)

        article_dict['subject'] = inputs.get('field_name', '')
        article_dict['difficulty'] = inputs.get('education_level', '')
        article_dict['seo_title'] = inputs.get('topic_name', inputs.get('keyword', '')).replace(' ', '_')
        article_dict['extra_information'] = config.get('extra_information', '')
        article_dict['type'] = config['type']
        article_dict['language'] = LANGUAGE_CODE_MAP[config['language']]
        if inputs.get('education_level') is not None:
            article_dict['audience'] = inputs['education_level'] + "_" + config['audience_group']
        else:
            article_dict['audience'] = config['audience_group']
        article_content = schema.ArticleContent.from_dict(article_dict)
        article_content = article_content.model_dump()

        if hands_on_practices_dict is not None:
            article_content['appendices'] = {"hands_on_practices": hands_on_practices_dict}
        return article_content
    
    async def generate_article_markdown_from_json(self, json_data: Dict) -> str:
        article = json_data
        markdown = ""
        markdown += f"# {article['article_name']}\n\n"
        markdown += f"{article['key_points']}\n\n"
        markdown += "[TOC]\n\n"
        markdown += f"{article['main_content']}\n\n"
        markdown += f"{article['applications']}\n\n"
        if article.get("appendices", {}).get("hands_on_practices", []):
            markdown += "## Hands-On Practices\n\n"
            hands_on_practices = article["appendices"]["hands_on_practices"]
            for practice in hands_on_practices:
                markdown += f"### Exercise {practice.get('id')}\n"
                markdown += f"{practice.get('problem')}\n"
                markdown += f"{practice.get('solution')}\n"
                markdown += f"{practice.get('answer')}\n\n"
        return markdown 

    async def simplify_json_for_proofread(self, raw_json_data: Dict) -> Dict:
        def trim_appendices(appendices: Dict) -> Dict:
            practices = appendices.get("hands_on_practices", [])
            if len(practices) != 0:
                return {
                    "hands_on_practices": [
                        {
                            "introduction": practice.get("introduction", ""),
                            "problem": practice.get("problem", ""),
                            "solution": practice.get("solution", ""),
                            "answer": practice.get("answer", "")
                        }
                        for practice in practices
                    ]
                }
            else:
                return ""
            
        json_data = {
            "article_name": raw_json_data.get("article_name", ""),
            "language": raw_json_data.get("language", ""),
            "scope": raw_json_data.get("scope", ""),
            "key_points": raw_json_data.get("key_points", ""),
            "main_content": raw_json_data.get("main_content", ""),
            "applications": raw_json_data.get("applications", ""),
            "appendices": trim_appendices(raw_json_data.get("appendices", {})),
            "quality_score": raw_json_data.get("quality_score", ""),
            "reflection": raw_json_data.get("reflection", ""),
        }
        return json_data

    async def proofread(self, original_json: Dict, language: str, article_type: str):
        try:
            original_json = await self.simplify_json_for_proofread(original_json)
            source_xml = dict_to_xml(original_json, root_tag="article", pretty_print=True, xml_declaration=False)
            user_prompt = f"The content to be proofread should be written in **{language}**. Here is the XML article to proofread:\n```xml\n{source_xml}\n```."
            if article_type == "topic":
                system_prompt = prompt.proof_read_prompt(prompt.TOPIC_ARTICLE_SCHEMA)
            elif article_type == "keyword":
                system_prompt = prompt.proof_read_prompt(prompt.KEYWORD_ARTICLE_SCHEMA)
            response = await litellm.acompletion(
                model=self.model_gemini_2_5_pro,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                **self.model_kwargs
            )
            content = response['choices'][0]['message']['content']
            content = remove_xml_wrapper(content)
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error proofreading: {e}")
            if 'response' in locals() and response:
                try:
                    logger.error(response['choices'][0]['message']['content'])
                except:
                    logger.error(response)
            else:
                logger.error("response not assigned due to litellm.acompletion failure")
            return
        return content

    async def check_structure_match(self, old_dict, new_dict) -> bool:
        """Validate that the new LLM response matches the expected article schema."""
        if not isinstance(old_dict, dict) or not isinstance(new_dict, dict):
            return False
        if set(new_dict.keys()) != set(old_dict.keys()):
            return False
        # Validate that required string fields are actually strings
        string_fields = ["scope", "key_points", "main_content", "applications", "quality_score"]
        for field in string_fields:
            if not isinstance(new_dict[field], str):
                return False
        # Validate hands_on_practices structure: same number of problems
        if isinstance(old_dict.get("appendices", {}), dict) and isinstance(new_dict.get("appendices", {}), dict):
            old_practices = old_dict.get("appendices", {}).get("hands_on_practices", [])
            new_practices = new_dict.get("appendices", {}).get("hands_on_practices", [])
            if len(old_practices) != len(new_practices):
                return False
            # Validate practice fields if non-empty
            practice_fields = {"introduction", "problem", "solution", "answer"}
            for practice in new_practices:
                if not isinstance(practice, dict):
                    return False
                if set(practice.keys()) != practice_fields:
                    return False
                # Validate that all practice field values are strings
                for field in practice_fields:
                    if not isinstance(practice[field], str):
                        return False
        return True
    
    async def smart_merge_proof_read(self, original_json: str, new_xml: str):
        article_dict = xml_to_dict_with_root(new_xml)
        old_json = await self.simplify_json_for_proofread(original_json)
        if not await self.check_structure_match(old_json, article_dict.get("article", {})):
            logger.error(f"[{threading.current_thread().name}] Structure mismatch for {original_json['article_name']}")
            return
        
        quality_score = str(article_dict["article"]["quality_score"])
        if quality_score.isdigit():
            if quality_score == "0":
                logger.warning(f"[{threading.current_thread().name}] {original_json['article_name']} has quality_score=0")
        else:
            logger.warning(f"[{threading.current_thread().name}] {original_json['article_name']} wrong quality_score: {quality_score}")
            return None

        # Preserve article_name and language to prevent overwriting original values
        article_dict["article"].pop("article_name", None)
        article_dict["article"].pop("language", None)

        # Create updated JSON data by merging proofread content with original
        updated_json_data = original_json.copy()
        updated_json_data.update(article_dict["article"])
        
        # add back the problem id number (simple and safe after structure validation)
        old_practices = original_json.get("appendices", {}).get("hands_on_practices", [])
        new_practices = updated_json_data.get("appendices", {}).get("hands_on_practices", [])
        for old_practice, new_practice in zip(old_practices, new_practices):
            new_practice["id"] = old_practice["id"]
    
        # align with original {} format as updated_json_data["appendices"] will be ""
        if original_json["appendices"] == {}:
            updated_json_data["appendices"] = {}
        return updated_json_data

    async def generate_keyword_translation_json(self, article: str, config: Dict, inputs: Dict) -> str:
        article_dict = xml_to_dict_with_root(article)

        article_content = json.dumps(
            article_dict, ensure_ascii=False, indent=4)
        return article_content
    
    async def generate_entry_info_json(self, entry_info_list: List[Dict], article: str, config: Dict, inputs: Dict) -> str:
        entry_info_dict = xml_to_dict_with_root(article)
        entry_info_dict = entry_info_dict["entry_info"]['item']
        entry_info_dict = {int(entry_info.get("id")): entry_info["top_5_related_entries"] for entry_info in entry_info_dict}
        new_entry_info_list = []
        for item in entry_info_list:
            related_entries = []
            try:
                for related_entry in entry_info_dict[item["id"]]["item"]:
                    related_entries.append(int(related_entry["id"]))
                item["related_entries"] = related_entries
                new_entry_info_list.append(item.copy())
            except KeyError:
                print(f"[{threading.current_thread().name}] Entry {item['id']} not found in entry_info_dict")
                return
        return new_entry_info_list

    async def generate_keyword_info_json(self, article: str, config: Dict, inputs: Dict) -> str:
        keyword_info_dict = xml_to_dict_with_root(article)
        keyword_info_dict = keyword_info_dict["keyword_info"]['item']
        keyword_info_dict = {keyword_info.get("keyword_title"): keyword_info for keyword_info in keyword_info_dict}
        return keyword_info_dict

    async def generate_index_json(self, index_data: Dict, inputs: Dict, config: Dict) -> str:
        field_node = {
            'node_type': 'field',
            'field_id': index_data['field_id'],
            'node_name': index_data['title'],
            'node_index': 0,
            'language': LANGUAGE_CODE_MAP[config['language']],
            'audience': inputs['difficulty'] + "_" + config['audience_group'],
            'article_type': config['type'],
            'extra_information': config['extra_information'],
            'child_nodes': []
        }
        for i, category in enumerate(index_data['category']):
            category_node = {
                'node_type': 'category',
                'field_id': index_data['field_id'],
                'node_name': category['name'],
                'node_index': i,
                'language': LANGUAGE_CODE_MAP[config['language']],
                'audience': inputs['difficulty'] + "_" + config['audience_group'],
                'article_type': config['type'],
                'extra_information': config['extra_information'],
                'child_nodes': []
            }
            field_node['child_nodes'].append(category_node)
            for j, sub_category in enumerate(category['sub_category']):
                chapter_node = {
                    'node_type': 'chapter',
                    'field_id': index_data['field_id'],
                    'node_name': sub_category['name'],
                    'node_index': j,
                    'language': LANGUAGE_CODE_MAP[config['language']],
                    'audience': inputs['difficulty'] + "_" + config['audience_group'],
                    'article_type': config['type'],
                    'extra_information': config['extra_information'],
                    'child_nodes': []
                }
                category_node['child_nodes'].append(chapter_node)

                for k, item in enumerate(sub_category['item']):
                    link_match = re.match(r'\[(.*?)\]\((.*?)\)', item['item'])
                    if link_match:
                        text, _ = link_match.groups()
                    else:
                        text = item['item']
                    
                    topic_node = {
                        'node_type': 'topic',
                        'field_id': index_data['field_id'],
                        'node_name': text,
                        'node_index': k,
                        'topic_id': int(item['topic_id']) if item.get('topic_id') and item['topic_id'].isdigit() else None,
                        'language': LANGUAGE_CODE_MAP[config['language']],
                        'audience': inputs['difficulty'] + "_" + config['audience_group'],
                        'article_type': config['type'],
                        'extra_information': config['extra_information'],
                        'child_nodes': []
                    }
                    chapter_node['child_nodes'].append(topic_node)
        return json.dumps(field_node, ensure_ascii=False, indent=4)


if __name__ == "__main__":
    import asyncio
    writer_agent = WriterAgent()
    text = "This is a test text."
    language = "Chinese"
    response = asyncio.run(writer_agent.translate(text, language, model=writer_agent.model_gemini_3_pro))
    print(response)