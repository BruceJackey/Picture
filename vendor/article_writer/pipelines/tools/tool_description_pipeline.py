from typing import Dict, List
import os
import json
import re
import threading
import dotenv
from datetime import datetime
from pathlib import Path

from article_writer.agents.prompts import prompt
from article_writer.utils.logging_config import setup_logging
from article_writer.utils.xml_utils import xml_to_dict_with_root
from article_writer.agents.retriever_agent import RetrieverAgent
from article_writer.agents.writer_agent import WriterAgent
from article_writer.agents.insert_link import InsertLink
from article_writer.scheduler import run_jobs

dotenv.load_dotenv(override=True)

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"tool_description_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

RUN_LIST = [
    "ABACUS_coding_practice_in_Materials",
    "ASE_coding_practice_in_Materials",
    "Biopython_coding_practice_in_Bioinformatics",
    "CVXPY_coding_practice_in_Computational_Mathematics",
    "DeePKS_coding_practice",
    "deepmd-kit_coding_practice",
    "DeePTB_coding_practice",
    "dflow_coding_practice",
    "DMFF_coding_practice",
    "dpdata_coding_practice",
    "Elmer_coding_practice_in_Multiphysics_Coupling",
    "fastp_coding_practice_in_Bioinformatics",
    "fealpy_coding_practice",
    "FiPy_coding_practice_in_Computational_Mathematics",
    "GPAW_coding_practice_in_Materials",
    "GPUMD_coding_practice",
    "i-PI_coding_practice_in_Materials",
    "jax-fem_coding_practice_in_Solid_Mechanics",
    "MAFFT_coding_practice_in_Bioinformatics",
    "minimap2_coding_practice_in_Bioinformatics",
    "MMseqs2_coding_practice_in_Bioinformatics",
    "OpenMDAO_coding_practice_in_Computational_Mathematics",
    "OpenMM_coding_practice_in_Materials",
    "Palabos_coding_practice_in_Fluid_Mechanics",
    "PeleC_coding_practice_in_Fluid_Mechanics",
    "PLINK2_coding_practice_in_Bioinformatics",
    "preCICE_coding_practice_in_Multiphysics_Coupling",
    "PyFR_coding_practice_in_Fluid_Mechanics",
    "pymatgen_coding_practice_in_Materials",
    "pySCENIC_coding_practice_in_Bioinformatics",
    "PySCF_coding_practice_in_Materials",
    "Scanpy_coding_practice_in_Bioinformatics",
    "scikit-fem_coding_practice_in_Solid_Mechanics",
    "scVelo_coding_practice_in_Bioinformatics",
    "scvi-tools_coding_practice_in_Bioinformatics",
    "SPAdes_coding_practice_in_Bioinformatics",
    "STAR_coding_practice_in_Bioinformatics",
    "SUNDIALS_coding_practice_in_Computational_Mathematics",
    "Uni-Mol_coding_practice"
]

def normalize_name(name: str) -> str:
    """Normalize name: lowercase and replace spaces with underscores, and remove any other special characters that might cause issues."""
    if not name:
        return ""
    # Convert to lowercase
    normalized = name.lower()
    # Replace spaces with underscores
    normalized = normalized.replace(" ", "_")
    # Remove any other special characters that might cause issues
    normalized = re.sub(r'[<>:"/\\|?*.]', '_', normalized)
    return normalized
    
RUN_LIST = set([normalize_name(tool_name.split('_coding_practice')[0]) for tool_name in RUN_LIST])

async def extract_tool_keywords(writer_agent: WriterAgent, tool_data: Dict) -> List[str]:
    """Extract keywords from tool information using LLM."""
    tool_name_value = tool_data.get("tool_name", "")
    original_profile = tool_data.get("original_profile", "")
    original_description = tool_data.get("original_description") or ""
    tags = tool_data.get("tags", []) or []
    
    keyword_input = prompt.ExtractToolKeywordsInput(
        tool_name=tool_name_value or "",
        one_line_profile=original_profile or "",
        detailed_description=original_description or "",
        tags=tags if isinstance(tags, list) else []
    )
    
    extracted_keywords = await writer_agent.extract_tool_keywords(keyword_input.model_dump())
    
    if not extracted_keywords:
        logger.warning(f"[{threading.current_thread().name}] No keywords extracted, using tool name as fallback")
        extracted_keywords = [tool_name_value.replace('_', ' ').replace('-', ' ')]
    
    logger.debug(
        f"[{threading.current_thread().name}] Extracted {len(extracted_keywords)} keywords: {extracted_keywords}"
    )
    
    return extracted_keywords


async def search_problems_by_keywords(retriever_agent: RetrieverAgent, extracted_keywords: List[str]) -> List[prompt.ProblemInfo]:
    """Search for problems using each keyword individually."""
    all_problems = []
    problem_ids_seen = set()
    
    for keyword in extracted_keywords:
        try:
            logger.debug(
                f"[{threading.current_thread().name}] Searching with keyword: {keyword}"
            )
            
            # Construct query variations for this keyword
            _, _, variations_result = await retriever_agent.construct_query_variations({"queries": [keyword]})
            
            if variations_result is None:
                logger.warning(f"[{threading.current_thread().name}] Failed to construct query variations for keyword: {keyword}")
                variations = [keyword]
            else:
                variations = variations_result.query_variations[0].variations if variations_result.query_variations else []
                if not variations:
                    variations = [keyword]
            
            # Search for relevant problems with this keyword
            keyword_problems = await retriever_agent.relevant_problems(keyword, variations, count=10)
            
            # Add unique problems (avoid duplicates)
            new_count = 0
            for problem in keyword_problems:
                if problem.problem_id not in problem_ids_seen:
                    problem_ids_seen.add(problem.problem_id)
                    all_problems.append(problem)
                    new_count += 1
            
            logger.debug(
                f"[{threading.current_thread().name}] Found {len(keyword_problems)} problems for keyword '{keyword}', "
                f"{new_count} new"
            )
            
        except Exception as e:
            logger.error(f"[{threading.current_thread().name}] Error searching with keyword '{keyword}': {e}")
            continue
    
    logger.debug(
        f"[{threading.current_thread().name}] Found {len(all_problems)} unique related problems across {len(extracted_keywords)} keywords"
    )
    
    return all_problems


async def select_top_problems(retriever_agent: RetrieverAgent, tool_name_value: str, original_profile: str, all_problems: List[prompt.ProblemInfo]) -> List[prompt.ProblemInfo]:
    """Select top 5 most relevant problems using LLM."""
    if len(all_problems) <= 5:
        logger.debug(
            f"[{threading.current_thread().name}] Using all {len(all_problems)} problems (less than 5)"
        )
        return all_problems
    
    logger.debug(
        f"[{threading.current_thread().name}] Selecting top 5 most relevant problems from {len(all_problems)} candidates"
    )
    
    select_input = prompt.ToolSelectProblemsInput(
        tool_name=tool_name_value,
        one_line_profile=original_profile or "",
        problems=all_problems
    )
    
    _, _, selected_problems_xml = await retriever_agent.select_problems(
        select_input.model_dump(),
        prompt.tool_select_problems_prompt()
    )
    
    if selected_problems_xml is None:
        logger.error(f"[{threading.current_thread().name}] Failed to select problems, using first 5 as fallback")
        return all_problems[:5]
    
    # Parse selected problems from XML
    selected_dict = xml_to_dict_with_root(selected_problems_xml)
    selected_problems_list = selected_dict.get("tool_problems", {}).get("selected_problems", {}).get("problem", [])
    
    if isinstance(selected_problems_list, dict):
        selected_problems_list = [selected_problems_list]
    
    # Get problem IDs from selection
    selected_ids = []
    for p in selected_problems_list:
        if isinstance(p, dict) and "id" in p:
            selected_ids.append(str(p["id"]))
        elif isinstance(p, str):
            selected_ids.append(p)
    
    # Filter problems to only selected ones
    problems = [p for p in all_problems if str(p.problem_id) in selected_ids]
    
    # If selection failed or returned wrong format, use first 5 as fallback
    if len(problems) == 0:
        logger.warning(f"[{threading.current_thread().name}] No problems selected, using first 5 as fallback")
        return all_problems[:5]
    
    logger.debug(
        f"[{threading.current_thread().name}] Selected {len(problems)} problems from {len(all_problems)} candidates"
    )
    
    return problems


async def retrieve_tool_problems(retriever_agent: RetrieverAgent, writer_agent: WriterAgent, tool_data: Dict, problems_file: Path) -> tuple[List[prompt.ProblemInfo], List[str]]:
    """Retrieve and select problems for a tool."""
    # Check if problems file already exists
    if os.path.exists(problems_file):
        logger.debug(
            f"[{threading.current_thread().name}] Problems file already exists, loading from file"
        )
        with open(problems_file, "r", encoding="utf-8") as f:
            problems_data = json.load(f)
        # Handle both old format (just "problems") and new format ("selected_problems")
        problems_list = problems_data.get("selected_problems", problems_data.get("problems", []))
        problems = [prompt.ProblemInfo.from_dict(p) for p in problems_list]
        extracted_keywords = problems_data.get("extracted_keywords", [])
        return problems, extracted_keywords
    
    # Step 1: Extract keywords using LLM
    extracted_keywords = await extract_tool_keywords(writer_agent, tool_data)
    
    # Step 2: Search for problems using each keyword
    all_problems = await search_problems_by_keywords(retriever_agent, extracted_keywords)
    
    # Step 3: Select top 5 most relevant problems
    tool_name_value = tool_data.get("tool_name", "")
    original_profile = tool_data.get("original_profile", "")
    problems = await select_top_problems(retriever_agent, tool_name_value, original_profile, all_problems)
    
    # Save problems
    problems_dict = {
        "tool_name": tool_name_value,
        "extracted_keywords": extracted_keywords,
        "total_candidates": len(all_problems),
        "selected_problems": [p.model_dump() for p in problems]
    }
    with open(problems_file, "w", encoding="utf-8") as f:
        json.dump(problems_dict, f, ensure_ascii=False, indent=4)
    logger.debug(
        f"[{threading.current_thread().name}] Saved {len(problems)} selected problems to {problems_file}"
    )
    
    return problems, extracted_keywords


def is_pure_string(value) -> bool:
    """Check if value is a pure string (not list, dict, etc.) and not empty."""
    return isinstance(value, str) and value.strip() != ""


async def insert_keyword_links(insert_link_agent: InsertLink, description: str, tool_name: str, language: str) -> tuple[str, Dict]:
    """Insert keyword links into description text.
    
    Returns:
        tuple: (linked_description, replacements_dict) where replacements_dict maps keyword to count
    """
    if not description:
        return description, {}
    
    logger.debug(
        f"[{threading.current_thread().name}] Inserting keyword links into description"
    )
    
    try:
        linked_description, replacements = await insert_link_agent.find_and_replace_with_aho_whole_words(
            description, tool_name, language
        )
        
        if replacements:
            logger.debug(
                f"[{threading.current_thread().name}] Inserted {len(replacements)} keyword links"
            )
        else:
            logger.debug(
                f"[{threading.current_thread().name}] No keyword links inserted"
            )
        
        return linked_description, replacements
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error inserting keyword links: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return description, {}  # Return original description on error


async def generate_tool_description(writer_agent: WriterAgent, insert_link_agent: InsertLink, tool_data: Dict, problems: List[prompt.ProblemInfo], enhanced_json_file: Path, config: Dict):
    """Generate enhanced tool description using LLM, insert keyword links, and save as enhanced JSON file."""
    if os.path.exists(enhanced_json_file):
        logger.debug(
            f"[{threading.current_thread().name}] Enhanced JSON file already exists"
        )
        return
    
    logger.debug(
        f"[{threading.current_thread().name}] Generating enhanced description"
    )
    
    tool_name_value = tool_data.get("tool_name", "")
    original_profile = tool_data.get("original_profile", "")
    original_description = tool_data.get("original_description") or ""
    tags = tool_data.get("tags", []) or []
    domain_info = tool_data.get("domain_info", []) or []
    
    # Prepare input for LLM
    tool_input = prompt.WriteToolDescriptionInput(
        tool_name=tool_name_value or "",
        original_profile=original_profile or "",
        original_description=original_description,
        tags=tags if isinstance(tags, list) else [],
        domain_info=domain_info if isinstance(domain_info, list) else [],
        problems=problems
    )
    
    # Call LLM to generate description (now returns XML with multiple fields)
    llm_response = await writer_agent.generate_tool_description(tool_input.model_dump())
    
    if llm_response is None:
        logger.error(f"[{threading.current_thread().name}] Failed to generate description")
        return
    
    # Parse XML response to extract all fields
    try:
        # Remove XML wrapper if present and ensure proper structure
        xml_content = llm_response.strip()
        if not xml_content.startswith("<tool_content>"):
            # Try to find and extract the tool_content section
            if "<tool_content>" in xml_content:
                start = xml_content.find("<tool_content>")
                end = xml_content.rfind("</tool_content>") + len("</tool_content>")
                xml_content = xml_content[start:end]
            else:
                logger.warning(f"[{threading.current_thread().name}] XML structure not found, attempting to parse as-is")
        
        tool_content_dict = xml_to_dict_with_root(xml_content)
        if tool_content_dict is None:
            raise ValueError("Failed to parse XML response")
        tool_content = tool_content_dict.get("tool_content", {})
        
        # Extract all fields from XML
        llm_description = tool_content.get("description", "").strip()
        tool_profile = tool_content.get("tool_profile", "").strip()
        page_summary = tool_content.get("page_summary", "").strip()
        keypoints = tool_content.get("keypoints", "").strip()
        problem_relevances_data = tool_content.get("problem_relevances", {})
        
        # Fallback to original_profile if tool_profile is empty
        if not tool_profile:
            tool_profile = original_profile or ""
        
        # Extract problem relevances from XML structure
        problem_relevances = {}
        if problem_relevances_data:
            # Handle both list and dict formats
            problem_list = problem_relevances_data.get("problem", [])
            if isinstance(problem_list, dict):
                problem_list = [problem_list]
            
            for prob_item in problem_list:
                if isinstance(prob_item, dict):
                    problem_id = prob_item.get("id", "")
                    relevance_summary = prob_item.get("relevance_summary", "").strip()
                    if problem_id and relevance_summary:
                        problem_relevances[str(problem_id)] = relevance_summary
        
        logger.debug(
            f"[{threading.current_thread().name}] Extracted fields: description ({len(llm_description)} chars), "
            f"tool_profile ({len(tool_profile)} chars), page_summary ({len(page_summary)} chars), "
            f"keypoints ({len(keypoints)} chars), {len(problem_relevances)} problem relevances"
        )
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error parsing XML response: {e}")
        logger.error(f"[{threading.current_thread().name}] Response content: {llm_response[:500]}")
        # Fallback: treat entire response as description
        llm_description = llm_response
        tool_profile = original_profile or ""
        page_summary = ""
        keypoints = ""
        problem_relevances = {}
    
    # Step 2: Insert keyword links into the description
    language = config.get("language", "English")
    llm_description_with_links, keyword_replacements = await insert_keyword_links(
        insert_link_agent, llm_description, tool_name_value, language
    )
    
    # Step 3: Extract related fields and entries from selected problems
    related_fields = set()
    related_entries = set()
    related_entry_summaries = {}  # Map entry_name to summary
    
    for problem in problems:
        field_name = problem.field_name
        topic_name = problem.topic_name
        
        if field_name:
            related_fields.add(normalize_name(field_name))
        
        if topic_name:
            entry_name = normalize_name(field_name) + "-" + normalize_name(topic_name)
            related_entries.add(entry_name)
            # Map entry_name to this problem's relevance summary
            problem_id = str(problem.problem_id)
            if problem_id in problem_relevances:
                related_entry_summaries[entry_name] = problem_relevances[problem_id]
    
    # Step 4: Extract related keywords from insert link replacements
    related_keywords = set()
    if keyword_replacements:
        for keyword in keyword_replacements.keys():
            related_keywords.add(normalize_name(keyword))
    
    # Create enhanced JSON with all generated fields and related fields/entries/keywords
    # Note: tool_data.copy() preserves all original fields including original_profile and original_description
    enhanced_tool_data = tool_data.copy()
    enhanced_tool_data["tool_profile"] = tool_profile  # New generated field (different from original_profile)
    enhanced_tool_data["llm_detailed_description"] = llm_description_with_links  # New generated field (different from original_description)
    enhanced_tool_data["page_summary"] = page_summary
    enhanced_tool_data["keypoints"] = keypoints
    enhanced_tool_data["related_fields"] = sorted(list(related_fields))
    enhanced_tool_data["related_entries"] = sorted(list(related_entries))
    enhanced_tool_data["related_entry_summaries"] = related_entry_summaries  # Dict mapping entry_name to summary
    enhanced_tool_data["related_keywords"] = sorted(list(related_keywords))
    enhanced_tool_data["problem_relevances"] = problem_relevances  # Dict mapping problem_id to relevance_summary
    # original_profile and original_description are preserved from tool_data.copy()
    
    # Check if required fields are pure strings
    fields_to_check = {
        "tool_profile": tool_profile,
        "page_summary": page_summary,
        "llm_detailed_description": llm_description_with_links,
        "keypoints": keypoints
    }
    
    invalid_fields = []
    for field_name, field_value in fields_to_check.items():
        if not is_pure_string(field_value):
            invalid_fields.append(field_name)
            if not isinstance(field_value, str):
                logger.warning(
                    f"[{threading.current_thread().name}] Field '{field_name}' is not a pure string (type: {type(field_value).__name__}), "
                    f"value: {str(field_value)[:100]}"
                )
            else:
                logger.warning(
                    f"[{threading.current_thread().name}] Field '{field_name}' is empty or whitespace-only"
                )
    
    # Determine output file name
    if invalid_fields:
        output_file = enhanced_json_file.parent / "invalid.json"
        logger.warning(
            f"[{threading.current_thread().name}] Invalid fields detected: {invalid_fields}. "
            f"Saving to {output_file} instead of {enhanced_json_file.name}"
        )
    else:
        output_file = enhanced_json_file
    
    # Save enhanced JSON file
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(enhanced_tool_data, f, indent=2, ensure_ascii=False)
    
    if invalid_fields:
        logger.warning(
            f"[{threading.current_thread().name}] Saved invalid JSON to {output_file.name} due to invalid fields: {invalid_fields}. "
            f"Stopping execution."
        )
        return  # Stop execution if invalid fields detected
    else:
        logger.info(
            f"[{threading.current_thread().name}] Generated and saved enhanced JSON with llm_detailed_description (with keyword links), "
            f"tool_profile, page_summary, keypoints, {len(related_fields)} related fields, "
            f"{len(related_entries)} related entries, {len(related_entry_summaries)} entry summaries, "
            f"{len(related_keywords)} related keywords, {len(problem_relevances)} problem relevances"
        )


async def tool_description_pipeline(agent, config: Dict, input: Dict):
    """
    Main pipeline function that matches scheduler signature.
    Agent should be a tuple (retriever_agent, writer_agent, insert_link_agent) or a dict with all.
    """
    try:
        # Unpack agents
        if isinstance(agent, tuple):
            retriever_agent, writer_agent, insert_link_agent = agent
        else:
            retriever_agent = agent["retriever_agent"]
            writer_agent = agent["writer_agent"]
            insert_link_agent = agent["insert_link_agent"]
        
        tool_file_path = input["tool_file_path"]
        tool_name = input["tool_name"]
        output_dir = Path(config["output_dir"])
        
        # Create output directory if it doesn't exist
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Output file paths
        problems_file = output_dir / tool_name / f"{tool_name}_problems.json"
        enhanced_json_file = output_dir / tool_name / f"{tool_name}_enhanced.json"

        os.makedirs(output_dir / tool_name, exist_ok=True)
        
        # Load tool data
        with open(tool_file_path, "r", encoding="utf-8") as f:
            tool_data = json.load(f)
        
        # Step 1: Retrieve and select problems
        problems, extracted_keywords = await retrieve_tool_problems(
            retriever_agent, writer_agent, tool_data, problems_file
        )
        
        # Step 2: Generate enhanced description, insert keyword links, and save as enhanced JSON
        await generate_tool_description(writer_agent, insert_link_agent, tool_data, problems, enhanced_json_file, config)
        
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error in tool_description_pipeline: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return
    return


def main():
    retriever_agent = RetrieverAgent()
    writer_agent = WriterAgent()
    config = json.load(open("article_writer/configs/tool_description.json", "r", encoding="utf-8"))
    
    # Load keywords for link insertion
    keywords_file = config.get("keywords_file")
    if not os.path.exists(keywords_file):
        logger.error(f"Keywords file not found: {keywords_file}")
        return 1
    
    with open(keywords_file, "r", encoding="utf-8") as f:
        keywords_data = json.load(f)
    
    insert_link_agent = InsertLink(
        keywords_data,
        link_format="new_keyword"
    )
    
    input_dir = Path(config["input_dir"])
    output_dir = Path(config["output_dir"])
    
    if not input_dir.exists():
        logger.error(f"Input directory not found: {input_dir}")
        return 1
    
    # Create output directory if it doesn't exist
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Find all tool directories (each tool has its own folder with JSON file inside)
    tool_dirs = [d for d in input_dir.iterdir() if d.is_dir() and d.name != "_summary"]
    
    logger.info(f"Found {len(tool_dirs)} tool directories to process")
    
    # Prepare inputs
    all_inputs = []
    found = set()
    for tool_dir in tool_dirs:
        tool_name = tool_dir.name  # Directory name is the tool name
        tool_file = tool_dir / f"{tool_name}.json"  # JSON file is inside the directory
        
        if not tool_file.exists():
            logger.warning(f"Tool JSON file not found: {tool_file}, skipping")
            continue
        
        # Check if already processed
        problems_file = output_dir / tool_name / f"{tool_name}_problems.json"
        enhanced_json_file = output_dir / tool_name / f"{tool_name}_enhanced.json"
        
        # Skip if both files exist
        if problems_file.exists() and enhanced_json_file.exists():
            logger.debug(f"Skipping {tool_name} - already processed")
            continue
        
        input_data = {
            "tool_file_path": str(tool_file),
            "tool_name": tool_name,
            "target_folder": output_dir
        }
        all_inputs.append(input_data)
    
    logger.info(f"Collected {len(all_inputs)} tools to process")
    
    # Create agent tuple for scheduler
    agents = (retriever_agent, writer_agent, insert_link_agent)
    
    # Run jobs using scheduler
    run_jobs(agents, config, all_inputs, tool_description_pipeline, config['n_workers'], None)
    
    logger.info("Finished processing all tools")
    return 0



if __name__ == "__main__":
    exit(main())

