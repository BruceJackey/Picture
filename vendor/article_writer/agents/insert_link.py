import ahocorasick
import json
import re
import random
from typing import Dict, List, Tuple
from article_writer.agents.writer_agent import LANGUAGE_CODE_MAP, STYLE_CODE_MAP

WHITELIST_KEYWORDS = set([
    "酐", "氧", "醇", "嵴", "秩", "氢", "铥", "钠", "熵", "锡", "酶", "硒", "焓", "鞘", "锂",
    "谱", "钾", "氖", "苯", "簇", "硫", "㶲", "钠", "碘", "鞅", "酯", "烃", "硅", "矽", "醚",
    "锿", "碳", "栈", "铷", "氨", "氘",
])

BLACKLIST_KEYWORDS = set([
    "connections",
    "system",
    "physics",
    "chemistry",
    "biology",
    "astronomy",
    "mathematics",
    "precision",
    "python",
    "连接",
    "导电",
    "演化",
    "物理",
    "物理学",
    "化学",
    "生物",
    "天文",
    "数学",
    "精度",
])

class InsertLink:
    def __init__(self, keywords_data: list, link_format: str = "new_keyword"):
        self.min_keyword_length = 5
        self.link_format = link_format
        self.keywords_list, self.keywords_map = self.load_keywords(keywords_data)
        self.automaton = self.create_aho_corasick_automaton(self.keywords_map)

    def create_aho_corasick_automaton(self, keywords_map: Dict[str, int]) -> ahocorasick.Automaton:
        A = ahocorasick.Automaton()
        for keyword in keywords_map.keys():
            A.add_word(keyword, (len(keyword), keyword))
        A.make_automaton()
        return A

    def load_keywords(self, data: List[Dict]) -> Tuple[List[str], Dict[str, int]]:
        """
        Load keywords from db

        Returns:
            Tuple[List[str], Dict[str, int]]: (keywords_list, keyword_to_index_dict)
        """
        try:
            keywords_list = []
            keyword_to_index = {}
            error_count = 0
            total_count = 0
            for item in data:
                total_count += 1
                try:
                    keyword = item['keyword'].replace('_', ' ')
                    if len(keyword) < self.min_keyword_length:
                        continue
                    if item['article_id'] is None or item['article_id'] == '':
                        continue
                    if item['suitability_score'] is None or item['suitability_score'] == '' or not isinstance(item['suitability_score'], int):
                        continue
                    if item['suitability_score'] < 8:
                        continue
                    if keyword in BLACKLIST_KEYWORDS:
                        continue
                    if item.get("high_frequency", False):
                        continue
                    sample_ratio = item.get("sample_ratio", 1.0)
                    if item.get("translations") is None:
                        keywords_list.append(keyword)
                        keyword_to_index[keyword] =  {
                            "keyword": item["keyword"],
                            "keyword_id": item["keyword_id"],
                            "article_id": item['article_id'],
                            "entry_id": item['entry_id'],
                            "sample_ratio": sample_ratio
                        }
                    else:
                        translation = item['translations']['translation']
                        if isinstance(translation, str):
                            translation = [translation]
                        for t in translation:
                            if len(t) < 2 and t not in WHITELIST_KEYWORDS:
                                continue
                            if t in BLACKLIST_KEYWORDS:
                                continue
                            keywords_list.append(t)
                            keyword_to_index[t] =  {
                                "keyword": item["keyword"],
                                "keyword_id": item["keyword_id"],
                                "entry_id": item['entry_id'],
                                "article_id": item['article_id'],
                                "sample_ratio": sample_ratio
                            }
                except Exception as e:
                    error_count += 1
                    print("Error in loading keywords: ", item)
                    import traceback
                    traceback.print_exc()
                    continue
            print(f"Added {len(keyword_to_index)} keywords, {error_count} errors")
            return keywords_list, keyword_to_index

        except FileNotFoundError:
            print("Error: merged_keywords.json not found. Please run load_keywords.py first.")
            return [], {}
        except Exception as e:
            print(f"Error loading keywords: {e}")
            import traceback
            traceback.print_exc()
            return [], {}

    async def find_and_replace_with_aho_whole_words(self, article: str, article_name: str, language: str):
        """
        Use Aho-Corasick algorithm to find and replace whole words.
            - Prefer longer matches.
            - Only match whole words.
        """

        potential_matches = []
        # A.iter() returns (end_index, (keyword_length, keyword))
        transformed_article = article
        pattern = r'\$\$.*?\$\$|\$[^\$]*\$'
        transformed_article = re.sub(pattern, lambda m: '*' * len(m.group(0)), transformed_article, flags=re.DOTALL)
        if len(article) != len(transformed_article):
            print(f"✗ Error: article length mismatch: {len(article)} != {len(transformed_article)}")
            return article, 0

        for end_index, (keyword_length, keyword) in self.automaton.iter(transformed_article):
            if keyword == article_name.lower().replace('_', ' '):
                # print(f"Skipping {keyword} because it is the article name")
                continue

            if self.keywords_map[keyword]['keyword'] == article_name.lower():
                # skipping if the keyword is the same as the article name
                continue
        
            start_index = end_index - keyword_length + 1

            # word boundary check
            if language == 'English':
                is_left_boundary_ok = (start_index == 0) or (not article[start_index - 1].isalnum())
                is_right_boundary_ok = (end_index == len(article) - 1) or (not article[end_index + 1].isalnum())
            else:
                is_left_boundary_ok = True
                is_right_boundary_ok = True

            if is_left_boundary_ok and is_right_boundary_ok:
                potential_matches.append((start_index, end_index, keyword))
        potential_matches.sort(key=lambda x: (x[0], -x[1]))

        i = 0
        final_matches = []
        while i < len(potential_matches):
            current_match = potential_matches[i]
            j = i + 1
            best_match = current_match
            while j < len(potential_matches) and potential_matches[j][0] <= current_match[1]:
                if (potential_matches[j][1] - potential_matches[j][0]) > (best_match[1] - best_match[0]):
                    best_match = potential_matches[j]
                j += 1

            final_matches.append(best_match)
            i = j

        result = list(article)
        replacements = {}
        for start, end, keyword in reversed(final_matches):
            original_keyword = ''.join(result[start: end + 1])
            if self.link_format == "entry_id":
                link = self.keywords_map[keyword].get('entry_id', None)
                replacement = f"[{original_keyword}](@entry_id:{link})"
            elif self.link_format == "new_keyword":
                link = self.keywords_map[keyword].get('keyword', None)
                replacement = f"[{original_keyword}](@keyword={link})"
            if link is None:
                continue
            if random.random() > self.keywords_map[keyword].get('sample_ratio', 1.0):
                continue
            result[start: end + 1] = list(replacement)
            original_keyword = self.keywords_map[keyword]['keyword']
            replacements[original_keyword] = replacements.get(original_keyword, 0) + 1

        return "".join(result), replacements


    async def process_json_file(self, input: Dict, config: Dict) -> Dict:
        """
        Process a single JSON file to replace keywords

        Args:
            input (Dict): Input dictionary containing source_file_path and target_file_path

        Returns:
            bool: True if successful, False otherwise
        """
        try:
            article_name = input.get("file_name", "")
            print(article_name)
            language = config.get("language", "")
            # Extract and process main_content
            main_content = input.get('main_content', '')
            if main_content:
                modified_main_content, main_replacements = await self.find_and_replace_with_aho_whole_words(main_content, article_name, language)
                input['main_content'] = modified_main_content
            else:
                main_replacements = {}

            # Extract and process applications
            applications = input.get('applications', '')
            if applications:
                modified_applications, app_replacements = await self.find_and_replace_with_aho_whole_words(applications, article_name, language)
                input['applications'] = modified_applications
            else:
                app_replacements = {}

            if len(main_replacements) + len(app_replacements) > 0:
                print(f"✓ {len(main_replacements) + len(app_replacements)} replacements (main: {len(main_replacements)}, apps: {len(app_replacements)})")
            else:
                print(f"- No links found")

            return input.copy()

        except Exception as e:
            print(f"✗ Error processing: {e}")
            return None

    async def collect_statistics(self, input: Dict, config: Dict) -> Dict:
        """
        Process a single JSON file to replace keywords

        Args:
            input (Dict): Input dictionary containing source_file_path and target_file_path

        Returns:
        """
        try:
            article_name = input.get("file_name", "")
            print(article_name)
            language = config.get("language", "")
            # Extract and process main_content
            main_content = input.get('main_content', '')
            if main_content:
                _, main_replacements = await self.find_and_replace_with_aho_whole_words(main_content, article_name, language)
            else:
                main_replacements = {}

            # Extract and process applications
            applications = input.get('applications', '')
            if applications:
                _, app_replacements = await self.find_and_replace_with_aho_whole_words(applications, article_name, language)
            else:
                app_replacements = {}

            replacements = {}
            for word, count in main_replacements.items():
                replacements[word] = replacements.get(word, 0) + count
            for word, count in app_replacements.items():
                replacements[word] = replacements.get(word, 0) + count

            if len(replacements) > 0:
                print(f"✓ {len(replacements)} replacements (main: {len(main_replacements)}, apps: {len(app_replacements)})")
            else:
                print(f"- No links found")

            return replacements

        except Exception as e:
            print(f"✗ Error processing: {e}")
            return {}
