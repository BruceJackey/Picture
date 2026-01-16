from typing import Dict, List
import os
import json
import threading
import dotenv
from datetime import datetime
from pathlib import Path

from article_writer.utils.logging_config import setup_logging
from article_writer.agents.writer_agent import WriterAgent
from article_writer.scheduler import run_jobs
from article_writer.utils.xml_utils import dict_to_xml, xml_to_dict_with_root

dotenv.load_dotenv(override=True)

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"tool_index_tags_translation_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

TAG_TYPE_TO_TRANSLATE = ["capability"]

async def translate_node_names_pipeline(writer_agent: WriterAgent, config: Dict, input: Dict):
    """
    Translate node_name fields in tool_index_structure.json.
    Translates all nodes regardless of their type (domain/subdomain/etc).
    Saves each batch to a temporary file.
    
    Args:
        writer_agent: WriterAgent instance for translation
        config: Configuration dictionary with 'language' key
        input: Input dictionary with 'file_path', 'batch_data', 'start_index', and 'temp_dir' keys
    """
    try:
        batch_data = input["batch_data"]
        start_index = input.get("start_index", 0)
        temp_dir = input.get("temp_dir")
        batch_id = input.get("batch_id", start_index)
        language = config.get("language", "Chinese")
        
        logger.debug(
            f"[{threading.current_thread().name}] Translating {len(batch_data)} node names (batch {batch_id}, starting at index {start_index}) to {language}"
        )
        
        # Make a deep copy of batch_data to avoid modifying original
        import copy
        batch_data_copy = copy.deepcopy(batch_data)
        
        # Prepare translation input
        translation_items = []
        for item in batch_data_copy:
            node_name = item.get("node_name", "")
            if node_name:
                translation_items.append({
                    "node_id": item.get("node_id", ""),
                    "node_name": node_name
                })
        
        if not translation_items:
            logger.warning(f"[{threading.current_thread().name}] No node names to translate in batch")
            # Still save the batch translation mappings (node_id -> original node_name)
            if temp_dir:
                temp_file = Path(temp_dir) / f"batch_{batch_id}.json"
                translation_mappings = {}
                for item in batch_data_copy:
                    node_id = item.get("node_id", "")
                    original_name = item.get("node_name", "")
                    if node_id:
                        translation_mappings[node_id] = original_name
                with open(temp_file, "w", encoding="utf-8") as f:
                    json.dump(translation_mappings, f, indent=2, ensure_ascii=False)
            return
        
        # Create XML structure for batch translation
        translation_input = {
            "nodes": translation_items
        }
        input_xml = dict_to_xml(translation_input, root_tag="node_translation", pretty_print=True)
        
        # Translate
        translated_xml = await writer_agent.translate(input_xml, language)
        
        if translated_xml is None:
            logger.error(f"[{threading.current_thread().name}] Failed to translate node names")
            # Fallback: keep original names (already in item, no change needed)
        else:
            try:
                # Parse translated XML
                translated_dict = xml_to_dict_with_root(translated_xml, unwrap_default_root=False)
                node_translation = translated_dict.get("node_translation", {})
                nodes = node_translation.get("nodes", [])
                
                # Create a mapping from node_id to translated name
                translation_map = {}
                if isinstance(nodes, list):
                    for node in nodes:
                        if isinstance(node, dict):
                            node_id = node.get("node_id", "")
                            translated_name = node.get("node_name", "")
                            if node_id and translated_name:
                                translation_map[node_id] = translated_name
                elif isinstance(nodes, dict):
                    # Handle case where there's only one node
                    node_id = nodes.get("node_id", "")
                    translated_name = nodes.get("node_name", "")
                    if node_id and translated_name:
                        translation_map[node_id] = translated_name
                
                # Update batch data with translations - directly overwrite node_name
                for item in batch_data_copy:
                    node_id = item.get("node_id", "")
                    if node_id in translation_map:
                        item["node_name"] = translation_map[node_id]
                    else:
                        # Fallback: keep original name (already in item)
                        logger.warning(f"[{threading.current_thread().name}] No translation found for node_id: {node_id}")
            
            except Exception as e:
                logger.error(f"[{threading.current_thread().name}] Error parsing translated XML: {e}")
                import traceback
                logger.error(traceback.format_exc())
                # Fallback: keep original names (already in item)
        
        # Save batch to temporary file - only save node_id and translated node_name for matching
        if temp_dir:
            temp_file = Path(temp_dir) / f"batch_{batch_id}.json"
            # Save only translation mappings (node_id -> translated node_name)
            translation_mappings = {}
            for item in batch_data_copy:
                node_id = item.get("node_id", "")
                translated_name = item.get("node_name", "")
                if node_id:
                    translation_mappings[node_id] = translated_name
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(translation_mappings, f, indent=2, ensure_ascii=False)
            logger.debug(f"[{threading.current_thread().name}] Saved batch {batch_id} translations to {temp_file}")
        
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error translating node names: {e}")
        import traceback
        logger.error(traceback.format_exc())


async def translate_original_values_pipeline(writer_agent: WriterAgent, config: Dict, input: Dict):
    """
    Translate original_value fields in all_tags.json and store in tag_name field.
    Saves each batch to a temporary file.
    
    Args:
        writer_agent: WriterAgent instance for translation
        config: Configuration dictionary with 'language' key
        input: Input dictionary with 'file_path', 'batch_data', 'start_index', and 'temp_dir' keys
    """
    try:
        batch_data = input["batch_data"]
        start_index = input.get("start_index", 0)
        temp_dir = input.get("temp_dir")
        batch_id = input.get("batch_id", start_index)
        language = config.get("language", "Chinese")
        
        logger.debug(
            f"[{threading.current_thread().name}] Translating {len(batch_data)} tag values (batch {batch_id}, starting at index {start_index}) to {language}"
        )
        
        # Make a deep copy of batch_data to avoid modifying original
        import copy
        batch_data_copy = copy.deepcopy(batch_data)
        
        # Prepare translation input
        translation_items = []
        for item in batch_data_copy:
            original_value = item.get("original_value", "")
            if original_value:
                translation_items.append({
                    "index": len(translation_items),
                    "original_value": original_value.replace("-", " ").replace("_", " ")
                })
        
        if not translation_items:
            logger.warning(f"[{threading.current_thread().name}] No tag values to translate in batch")
            # Still save the batch translation mappings (index -> original original_value as tag_name)
            if temp_dir:
                temp_file = Path(temp_dir) / f"batch_{batch_id}.json"
                translation_mappings = {}
                for i, item in enumerate(batch_data_copy):
                    translation_mappings[str(i)] = item.get("original_value", "")
                with open(temp_file, "w", encoding="utf-8") as f:
                    json.dump(translation_mappings, f, indent=2, ensure_ascii=False)
                logger.debug(f"[{threading.current_thread().name}] Saved batch {batch_id} (no items) to {temp_file}")
            return
        
        # Create XML structure for batch translation
        translation_input = {
            "tags": translation_items
        }
        input_xml = dict_to_xml(translation_input, root_tag="tag_translation", pretty_print=True)
        
        # Translate
        translated_xml = await writer_agent.translate(input_xml, language)
        
        if translated_xml is None:
            logger.error(f"[{threading.current_thread().name}] Failed to translate tag values")
            # Fallback: keep original values as tag_name
            for item in batch_data_copy:
                item["tag_name"] = item.get("original_value", "")
            # Still need to save the batch file even if translation failed
            if temp_dir:
                temp_file = Path(temp_dir) / f"batch_{batch_id}.json"
                translation_mappings = {}
                for i, item in enumerate(batch_data_copy):
                    translation_mappings[str(i)] = item.get("tag_name", item.get("original_value", ""))
                with open(temp_file, "w", encoding="utf-8") as f:
                    json.dump(translation_mappings, f, indent=2, ensure_ascii=False)
                logger.debug(f"[{threading.current_thread().name}] Saved batch {batch_id} (fallback) to {temp_file}")
            return
        else:
            try:
                # Parse translated XML
                translated_dict = xml_to_dict_with_root(translated_xml, unwrap_default_root=False)
                tag_translation = translated_dict.get("tag_translation", {})
                tags = tag_translation.get("tags", [])
                
                # Create a list of translated values
                translated_values = []
                if isinstance(tags, list):
                    for tag in tags:
                        if isinstance(tag, dict):
                            translated_value = tag.get("original_value", "")
                            translated_values.append(translated_value)
                elif isinstance(tags, dict):
                    # Handle case where there's only one tag
                    translated_value = tags.get("original_value", "")
                    translated_values.append(translated_value)
                
                # Update batch data with translations
                for i, item in enumerate(batch_data_copy):
                    if i < len(translated_values):
                        item["tag_name"] = translated_values[i]
                    else:
                        # Fallback to original value
                        item["tag_name"] = item.get("original_value", "")
                        logger.warning(f"[{threading.current_thread().name}] No translation found for index: {i}")
            
            except Exception as e:
                logger.error(f"[{threading.current_thread().name}] Error parsing translated XML: {e}")
                import traceback
                logger.error(traceback.format_exc())
                # Fallback: keep original values
                for item in batch_data_copy:
                    item["tag_name"] = item.get("original_value", "")
        
        # Save batch to temporary file - save index to translation mapping
        # This must always execute, even if translation failed
        if temp_dir:
            temp_file = Path(temp_dir) / f"batch_{batch_id}.json"
            # Save index to translated tag_name mapping
            translation_mappings = {}
            for i, item in enumerate(batch_data_copy):
                translation_mappings[str(i)] = item.get("tag_name", item.get("original_value", ""))
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(translation_mappings, f, indent=2, ensure_ascii=False)
            logger.debug(f"[{threading.current_thread().name}] Saved batch {batch_id} translations to {temp_file}")
        
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error translating tag values: {e}")
        import traceback
        logger.error(traceback.format_exc())


def translate_tool_index_structure(config: Dict):
    """
    Translate node_name fields in tool_index_structure.json.
    Processes all nodes regardless of type (domain/subdomain/etc).
    Saves each batch to temporary files, then assembles them into a new output file.
    """
    writer_agent = WriterAgent()
    tool_index_config = config["tool_index_structure"]
    file_path = Path(tool_index_config["input_file"])
    output_file = Path(tool_index_config["output_file"])
    existing_file_path = Path(tool_index_config["existing_file"])
    language = tool_index_config.get("language", "Chinese")
    
    if not file_path.exists():
        logger.error(f"File not found: {file_path}")
        return 1
    
    # Load the original JSON file
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    with open(existing_file_path, "r", encoding="utf-8") as f:
        existing_data = json.load(f)
    existing_domains = existing_data.get("domains", [])
    existing_subdomains = existing_data.get("subdomains", [])
    existing_nodes = {node.get("node_id"): node for node in existing_domains + existing_subdomains}
    
    # Get all nodes from three arrays: domains, subdomains, and tools
    all_domains = data.get("domains", [])
    all_subdomains = data.get("subdomains", [])
    
    # Combine all nodes for processing
    all_nodes = all_domains + all_subdomains
    all_nodes = [node for node in all_nodes if node.get("node_id") not in existing_nodes]
    
    logger.info(f"Found {len(all_domains)} domains, {len(all_subdomains)} subdomains to translate (total: {len(all_nodes)})")
    
    if len(all_nodes) == 0:
        logger.info("No nodes to translate")
        return 0
    
    # Create temporary directory for batch files
    temp_dir = Path(config.get("temp_dir", "temp_translation_batches"))
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_dir_nodes = temp_dir / "tool_index_structure"
    temp_dir_nodes.mkdir(parents=True, exist_ok=True)
    
    # Batch processing
    batch_size = config.get("batch_size", 50)
    n_workers = config.get("n_workers", 1)
    all_inputs = []
    
    for i in range(0, len(all_nodes), batch_size):
        batch = all_nodes[i:i + batch_size]
        batch_id = i // batch_size
        input_data = {
            "file_path": str(file_path),
            "target_folder": str(file_path.parent),
            "batch_data": batch,
            "start_index": i,
            "batch_id": batch_id,
            "temp_dir": str(temp_dir_nodes)
        }
        all_inputs.append(input_data)
    
    logger.info(f"Created {len(all_inputs)} batches for translation")
    
    # Prepare config for pipeline functions (needs language)
    pipeline_config = {"language": language}
    
    # Run jobs
    run_jobs(writer_agent, pipeline_config, all_inputs, translate_node_names_pipeline, n_workers, None)
    
    # Assemble all batches into final output
    logger.info("Assembling batches into final output file...")
    
    # Load all translation mappings from batch files
    translation_map = {}
    for batch_id in range(len(all_inputs)):
        batch_file = temp_dir_nodes / f"batch_{batch_id}.json"
        if batch_file.exists():
            with open(batch_file, "r", encoding="utf-8") as f:
                batch_translations = json.load(f)
                if isinstance(batch_translations, dict):
                    translation_map.update(batch_translations)
        else:
            logger.warning(f"Batch file not found: {batch_file}")
    
    # Create mappings from node_id to original node data for each type
    domains_map = {node.get("node_id"): node for node in all_domains}
    subdomains_map = {node.get("node_id"): node for node in all_subdomains}
    
    # Merge translations with original data for each type, ensuring all original fields are preserved
    def merge_translations(nodes_list, nodes_map):
        assembled = []
        for node in nodes_list:
            node_id = node.get("node_id", "")
            # Start with a copy of the original node to preserve all fields
            output_node = nodes_map.get(node_id, node).copy()

            if node_id in existing_nodes:
                output_node["node_name"] = existing_nodes[node_id].get("node_name", "")
            elif node_id in translation_map:
                output_node["node_name"] = translation_map[node_id]
            # If no translation found, node_name remains as original
            
            assembled.append(output_node)
        return assembled
    
    assembled_domains = merge_translations(all_domains, domains_map)
    assembled_subdomains = merge_translations(all_subdomains, subdomains_map)
    
    # Create output data structure with all original fields
    output_data = data.copy()
    output_data["domains"] = assembled_domains
    output_data["subdomains"] = assembled_subdomains
    output_data["tools"] = data.get("tools", []).copy() # keep original tools
    
    # Save to output file
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    # Verify output file has same number of nodes as original
    original_domains_count = len(all_domains)
    original_subdomains_count = len(all_subdomains)
    original_tools_count = len(data.get("tools", []))
    output_domains_count = len(output_data.get("domains", []))
    output_subdomains_count = len(output_data.get("subdomains", []))
    output_tools_count = len(output_data.get("tools", []))
    
    if (output_domains_count != original_domains_count or 
        output_subdomains_count != original_subdomains_count or 
        output_tools_count != original_tools_count):
        logger.error(
            f"Node count mismatch! "
            f"Original: domains={original_domains_count}, subdomains={original_subdomains_count}, tools={original_tools_count}. "
            f"Output: domains={output_domains_count}, subdomains={output_subdomains_count}, tools={output_tools_count}"
        )
        return 1
    
    logger.info(
        f"Verified node counts match: domains={output_domains_count}, "
        f"subdomains={output_subdomains_count}, tools={output_tools_count}"
    )
    logger.info(f"Finished translating tool_index_structure.json. Output saved to: {output_file}")
    
    # Clean up temporary files
    if config.get("cleanup_temp", True):
        import shutil
        if temp_dir_nodes.exists():
            shutil.rmtree(temp_dir_nodes)
            logger.info(f"Cleaned up temporary directory: {temp_dir_nodes}")
    
    return 0


def translate_all_tags(config: Dict):
    """
    Translate original_value fields in all_tags.json and store in tag_name field.
    Saves each batch to temporary files, then assembles them into a new output file.
    """
    writer_agent = WriterAgent()
    tags_config = config["tags"]
    file_path = Path(tags_config["input_file"])
    output_file = Path(tags_config["output_file"])
    existing_file_path = Path(tags_config["existing_file"])
    language = tags_config.get("language", "Chinese")
    
    if not file_path.exists():
        logger.error(f"File not found: {file_path}")
        return 1
    
    # Load the original JSON file
    with open(file_path, "r", encoding="utf-8") as f:
        all_tags_data = json.load(f)
    
    with open(existing_file_path, "r", encoding="utf-8") as f:
        existing_tags_data = json.load(f)
    existing_tags = {(tag.get("type"), tag.get("original_value")): tag for tag in existing_tags_data}
    
    data = [tag for tag in all_tags_data if tag.get("type") in TAG_TYPE_TO_TRANSLATE and (tag.get("type"), tag.get("original_value")) not in existing_tags]
    
    # Create mapping from all_tags_data index to data index
    all_tags_to_data_index = {}
    data_idx = 0
    for idx, tag in enumerate(all_tags_data):
        if tag.get("type") in TAG_TYPE_TO_TRANSLATE and (tag.get("type"), tag.get("original_value")) not in existing_tags:
            all_tags_to_data_index[idx] = data_idx
            data_idx += 1
    
    logger.info(f"Found {len(data)} tags to translate out of {len(all_tags_data)} total tags")
    
    if len(data) == 0:
        logger.info("No tags to translate")
        return 0
    
    # Create temporary directory for batch files
    temp_dir = Path(config.get("temp_dir", "temp_translation_batches"))
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_dir_tags = temp_dir / "all_tags"
    temp_dir_tags.mkdir(parents=True, exist_ok=True)
    
    # Batch processing
    batch_size = config.get("batch_size", 50)
    n_workers = config.get("n_workers", 1)
    all_inputs = []
    
    for i in range(0, len(data), batch_size):
        batch = data[i:i + batch_size]
        batch_id = i // batch_size
        input_data = {
            "target_folder": str(file_path.parent),
            "file_path": str(file_path),
            "batch_data": batch,
            "start_index": i,
            "batch_id": batch_id,
            "temp_dir": str(temp_dir_tags)
        }
        all_inputs.append(input_data)
    
    logger.info(f"Created {len(all_inputs)} batches for translation")
    
    # Prepare config for pipeline functions (needs language)
    pipeline_config = {"language": language}
    
    # Run jobs
    run_jobs(writer_agent, pipeline_config, all_inputs, translate_original_values_pipeline, n_workers, None)
    
    # Assemble all batches into final output
    logger.info("Assembling batches into final output file...")
    
    # Load all translation mappings from batch files (index -> translated tag_name)
    translation_map = {}
    for batch_id in range(len(all_inputs)):
        batch_file = temp_dir_tags / f"batch_{batch_id}.json"
        if batch_file.exists():
            with open(batch_file, "r", encoding="utf-8") as f:
                batch_translations = json.load(f)
                if isinstance(batch_translations, dict):
                    # Convert batch-local indices to global indices
                    start_idx = batch_id * batch_size
                    for local_idx_str, translated_name in batch_translations.items():
                        try:
                            local_idx = int(local_idx_str)
                            global_idx = start_idx + local_idx
                            translation_map[global_idx] = translated_name
                        except (ValueError, TypeError):
                            logger.warning(f"Invalid index in batch {batch_id}: {local_idx_str}")
        else:
            logger.warning(f"Batch file not found: {batch_file}")
    
    # Merge translations with original data, ensuring all original fields are preserved
    assembled_tags = []
    for idx, tag in enumerate(all_tags_data):
        # Start with a copy of the original tag to preserve all fields
        output_tag = tag.copy()
        
        # Add tag_name field with translation if available
        # translation_map uses indices from filtered data list, so we need to map
        if idx in all_tags_to_data_index:
            data_idx = all_tags_to_data_index[idx]
            if data_idx in translation_map:
                output_tag["tag_name"] = translation_map[data_idx]
            else:
                # If no translation found, use original original_value as fallback
                output_tag["tag_name"] = tag.get("original_value", "")
        else:
            if (tag.get("type"), tag.get("original_value")) in existing_tags:
                output_tag["tag_name"] = existing_tags[(tag.get("type"), tag.get("original_value"))].get("tag_name", "")
            else:
                # Tag doesn't need translation, use original original_value as fallback
                output_tag["tag_name"] = tag.get("original_value", "")
        
        assembled_tags.append(output_tag)
    
    # Save to output file
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(assembled_tags, f, indent=2, ensure_ascii=False)
    
    # Verify output file has same number of tags as original
    original_tags_count = len(all_tags_data)
    output_tags_count = len(assembled_tags)
    
    if output_tags_count != original_tags_count:
        logger.error(
            f"Tag count mismatch! "
            f"Original: {original_tags_count} tags, Output: {output_tags_count} tags"
        )
        return 1
    
    logger.info(f"Verified tag count matches: {output_tags_count} tags")
    logger.info(f"Finished translating all_tags.json. Output saved to: {output_file}")
    
    # Clean up temporary files
    if config.get("cleanup_temp", True):
        import shutil
        if temp_dir_tags.exists():
            shutil.rmtree(temp_dir_tags)
            logger.info(f"Cleaned up temporary directory: {temp_dir_tags}")
    
    return 0


async def generate_index_tag_description_pipeline(writer_agent: WriterAgent, config: Dict, input: Dict):
    """
    Generate descriptions for domains/subdomains/tags.
    Processes items in batches of 10 per LLM call.
    Saves each batch to a temporary file.
    
    Args:
        writer_agent: WriterAgent instance for generation
        config: Configuration dictionary
        input: Input dictionary with 'batch_data', 'start_index', 'temp_dir', 'batch_id', 'tool_index_data', 'all_tags_data' keys
    """
    try:
        batch_data = input["batch_data"]
        start_index = input.get("start_index", 0)
        temp_dir = input.get("temp_dir")
        batch_id = input.get("batch_id", start_index)
        
        # Batch size for LLM calls (process 10 items per call)
        llm_batch_size = config.get("llm_batch_size", 10)
        
        logger.info(
            f"[{threading.current_thread().name}] Generating descriptions for {len(batch_data)} items (batch {batch_id}, starting at index {start_index}), temp_dir={temp_dir}, llm_batch_size={llm_batch_size}"
        )
        
        # Make a deep copy of batch_data to avoid modifying original
        import copy
        batch_data_copy = copy.deepcopy(batch_data)
        
        # Prepare generation input for each item
        descriptions = {}
        
        # Process items in batches of llm_batch_size
        try:
            for i in range(0, len(batch_data_copy), llm_batch_size):
                sub_batch = batch_data_copy[i:i + llm_batch_size]
                sub_batch_items = []
                
                # Prepare input for batch LLM call
                for item in sub_batch:
                    tag_type = item.get("tag_type", "")
                    tag_id = item.get("tag_id", "")
                    tag_name = item.get("tag_name", "")
                    reference_items = item.get("reference_items", [])
                    
                    if not tag_name:
                        logger.warning(f"[{threading.current_thread().name}] No tag_name found for item: {tag_id}")
                        descriptions[tag_id] = ""
                        continue
                    
                    sub_batch_items.append({
                        "tag_type": tag_type,
                        "tag_name": tag_name,
                        "reference_items": reference_items,
                        "tag_id": tag_id  # Include tag_id for matching in response
                    })
                
                if not sub_batch_items:
                    continue
                
                # Prepare batch input for LLM
                batch_input = {
                    "tags": sub_batch_items
                }
                
                # Generate descriptions for this sub-batch
                descriptions_xml = await writer_agent.generate_index_tag_descriptions_batch(batch_input)
                
                if descriptions_xml is None:
                    logger.error(f"[{threading.current_thread().name}] Failed to generate descriptions for sub-batch {i//llm_batch_size}")
                    # Fallback: set empty descriptions for all items in this sub-batch
                    for item in sub_batch_items:
                        descriptions[item.get("tag_id", "")] = ""
                else:
                    try:
                        # Parse XML to extract descriptions
                        from article_writer.utils.xml_utils import xml_to_dict_with_root
                        descriptions_dict = xml_to_dict_with_root(descriptions_xml, unwrap_default_root=False)
                        descriptions_root = descriptions_dict.get("descriptions", {})
                        
                        # Handle both list and dict formats
                        description_list = []
                        if isinstance(descriptions_root, dict):
                            # Check if there's a single description or multiple
                            if "description" in descriptions_root:
                                desc = descriptions_root["description"]
                                if isinstance(desc, list):
                                    description_list = desc
                                else:
                                    description_list = [desc]
                        elif isinstance(descriptions_root, list):
                            description_list = descriptions_root
                        
                        # Create a mapping from tag_id to description
                        tag_id_to_description = {}
                        for desc_item in description_list:
                            if isinstance(desc_item, dict):
                                # Get tag_id from attributes (etree_to_dict puts attributes directly in dict)
                                tag_id_attr = desc_item.get("tag_id") or desc_item.get("@tag_id")
                                # Get description text
                                description_text = desc_item.get("#text", "")
                                if not description_text:
                                    # If no #text, try other possible keys
                                    description_text = desc_item.get("description", "")
                                    if isinstance(description_text, dict):
                                        description_text = description_text.get("#text", "") or str(description_text)
                                    elif not isinstance(description_text, str):
                                        description_text = str(description_text)
                                
                                if tag_id_attr:
                                    tag_id_to_description[tag_id_attr] = description_text
                        
                        # Match descriptions to items by tag_id first, then by order
                        for idx, item in enumerate(sub_batch_items):
                            tag_id = item.get("tag_id", "")
                            if tag_id in tag_id_to_description:
                                descriptions[tag_id] = tag_id_to_description[tag_id]
                            elif idx < len(description_list):
                                # Fallback: match by order
                                desc_item = description_list[idx]
                                if isinstance(desc_item, dict):
                                    description_text = desc_item.get("#text", "")
                                    if not description_text:
                                        description_text = desc_item.get("description", "")
                                        if isinstance(description_text, dict):
                                            description_text = description_text.get("#text", "") or str(description_text)
                                        elif not isinstance(description_text, str):
                                            description_text = str(description_text)
                                    descriptions[tag_id] = description_text
                                else:
                                    descriptions[tag_id] = str(desc_item)
                            else:
                                logger.warning(f"[{threading.current_thread().name}] No description found for tag_id: {tag_id}")
                                descriptions[tag_id] = ""
                    
                    except Exception as e:
                        logger.error(f"[{threading.current_thread().name}] Error parsing descriptions XML for sub-batch {i//llm_batch_size}: {e}")
                        import traceback
                        logger.error(traceback.format_exc())
                        # Fallback: set empty descriptions for all items in this sub-batch
                        for item in sub_batch_items:
                            descriptions[item.get("tag_id", "")] = ""
        finally:
            # Save batch to temporary file (always save, even if there was an error)
            if temp_dir:
                temp_file = Path(temp_dir) / f"batch_{batch_id}.json"
                try:
                    # Ensure parent directory exists
                    temp_file.parent.mkdir(parents=True, exist_ok=True)
                    with open(temp_file, "w", encoding="utf-8") as f:
                        json.dump(descriptions, f, indent=2, ensure_ascii=False)
                    logger.info(f"[{threading.current_thread().name}] Saved batch {batch_id} descriptions to {temp_file} ({len(descriptions)} items)")
                except Exception as save_error:
                    logger.error(f"[{threading.current_thread().name}] Error saving batch {batch_id} to {temp_file}: {save_error}")
                    import traceback
                    logger.error(traceback.format_exc())
            else:
                logger.warning(f"[{threading.current_thread().name}] No temp_dir provided, cannot save batch {batch_id}")
        
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error generating descriptions: {e}")
        import traceback
        logger.error(traceback.format_exc())


def generate_index_tags_descriptions(config: Dict):
    """
    Generate descriptions for domains, subdomains, and tags in tool_index_structure.json and all_tags.json.
    """
    writer_agent = WriterAgent()
    tool_index_config = config.get("tool_index_structure", {})
    tags_config = config.get("tags", {})
    
    tool_index_file = Path(tool_index_config.get("input_file", ""))
    all_tags_file = Path(tags_config.get("input_file", ""))
    output_file = Path(config.get("output_file", ""))
    
    if not tool_index_file.exists():
        logger.error(f"Tool index file not found: {tool_index_file}")
        return 1
    
    if not all_tags_file.exists():
        logger.error(f"All tags file not found: {all_tags_file}")
        return 1
    
    # Load data
    with open(tool_index_file, "r", encoding="utf-8") as f:
        tool_index_data = json.load(f)
    
    with open(all_tags_file, "r", encoding="utf-8") as f:
        all_tags_data = json.load(f)
    
    # Build mappings for quick lookup
    domains = {d.get("node_id"): d for d in tool_index_data.get("domains", [])}
    subdomains = {s.get("node_id"): s for s in tool_index_data.get("subdomains", [])}
    
    # Load mappings from preprocess output file
    mappings_file = Path(config.get("index_tags_mappings_file", ""))
    if not mappings_file:
        # Try to infer from tool_index_file path
        mappings_file = tool_index_file.parent / "index_tags_mappings.json"
    
    domain_to_subdomains = {}
    subdomain_to_capabilities = {}
    
    # Get capability tags for later use
    capability_tags = [tag for tag in all_tags_data if tag.get("type") == "capability"]
    
    if mappings_file.exists():
        logger.info(f"Loading index tags mappings from {mappings_file}")
        try:
            with open(mappings_file, "r", encoding="utf-8") as f:
                mappings_data = json.load(f)
            domain_to_subdomains = mappings_data.get("domain_to_subdomains", {})
            subdomain_to_capabilities = mappings_data.get("subdomain_to_capabilities", {})
            logger.info(f"Loaded mappings: {len(domain_to_subdomains)} domain->subdomain, {len(subdomain_to_capabilities)} subdomain->capability")
        except Exception as e:
            logger.warning(f"Error loading mappings file: {e}. Will build mappings from tool_index_data.")
            mappings_file = None
    
    # Fallback: build mappings from tool_index_data if mappings file not found
    if not mappings_file or not mappings_file.exists():
        logger.info("Building mappings from tool_index_data (fallback method)")
        # Build domain -> subdomains mapping
        for subdomain in subdomains.values():
            parent_id = subdomain.get("parent_node_id")
            if parent_id:
                if parent_id not in domain_to_subdomains:
                    domain_to_subdomains[parent_id] = []
                domain_to_subdomains[parent_id].append(subdomain.get("node_name", ""))
        
        # For subdomain -> capabilities, we can't build it from tool_index_data alone
        # Use all capability tags as fallback
        all_capability_names = [tag.get("tag_name", tag.get("original_value", "")) for tag in capability_tags]
        for subdomain_id in subdomains.keys():
            subdomain_to_capabilities[subdomain_id] = all_capability_names[:20]  # Limit to first 20
        logger.warning("Using all capability tags as fallback for subdomain->capability mapping")
    
    # Prepare items for description generation
    items_to_process = []
    
    # Add domains
    for domain_id, domain in domains.items():
        reference_items = domain_to_subdomains.get(domain_id, [])
        items_to_process.append({
            "tag_type": "domain",
            "tag_id": domain_id,
            "tag_name": domain.get("node_name", ""),
            "reference_items": reference_items
        })
    
    # Add subdomains
    for subdomain_id, subdomain in subdomains.items():
        # Get capabilities for this subdomain
        capabilities = subdomain_to_capabilities.get(subdomain_id, [])
        items_to_process.append({
            "tag_type": "subdomain",
            "tag_id": subdomain_id,
            "tag_name": subdomain.get("node_name", ""),
            "reference_items": capabilities[:20] if isinstance(capabilities, list) else []  # Limit to first 20 for context
        })
    
    # Add tags (capability tags)
    for tag in capability_tags:
        tag_id = f"{tag.get('type')}-{tag.get('original_value', '')}"
        items_to_process.append({
            "tag_type": "tag",
            "tag_id": tag_id,
            "tag_name": tag.get("tag_name", tag.get("original_value", "")),
            "reference_items": []  # Tags don't have reference items
        })
    
    logger.info(f"Found {len(items_to_process)} items to generate descriptions for")
    logger.info(f"  - Domains: {len(domains)}")
    logger.info(f"  - Subdomains: {len(subdomains)}")
    logger.info(f"  - Tags: {len(capability_tags)}")
    
    if len(items_to_process) == 0:
        logger.info("No items to process")
        return 0
    
    # Create temporary directory for batch files
    temp_dir = Path(config.get("temp_dir", "temp_translation_batches"))
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_dir_descriptions = temp_dir / "index_tags_descriptions"
    temp_dir_descriptions.mkdir(parents=True, exist_ok=True)
    
    # Batch processing
    batch_size = config.get("batch_size", 50)
    n_workers = config.get("n_workers", 1)
    all_inputs = []
    
    for i in range(0, len(items_to_process), batch_size):
        batch = items_to_process[i:i + batch_size]
        batch_id = i // batch_size
        input_data = {
            "batch_data": batch,
            "start_index": i,
            "batch_id": batch_id,
            "temp_dir": str(temp_dir_descriptions),
            "target_folder": str(temp_dir_descriptions),
            "tool_index_data": tool_index_data,
            "all_tags_data": all_tags_data
        }
        all_inputs.append(input_data)
    
    logger.info(f"Created {len(all_inputs)} batches for description generation")
    
    # Prepare config for pipeline functions
    pipeline_config = {
        "llm_batch_size": config.get("llm_batch_size", 10)
    }
    
    # Run jobs
    run_jobs(writer_agent, pipeline_config, all_inputs, generate_index_tag_description_pipeline, n_workers, None)
    
    # Assemble all batches into final output
    logger.info("Assembling batches into final output file...")
    
    # Load all descriptions from batch files
    descriptions_map = {}
    for batch_id in range(len(all_inputs)):
        batch_file = temp_dir_descriptions / f"batch_{batch_id}.json"
        if batch_file.exists():
            with open(batch_file, "r", encoding="utf-8") as f:
                batch_descriptions = json.load(f)
                if isinstance(batch_descriptions, dict):
                    descriptions_map.update(batch_descriptions)
        else:
            logger.warning(f"Batch file not found: {batch_file}")
    
    # Create output data structure
    output_data = {
        "domains": [],
        "subdomains": [],
        "tags": []
    }
    
    # Add domains with descriptions
    for domain_id, domain in domains.items():
        domain_output = domain.copy()
        domain_output["description"] = descriptions_map.get(domain_id, "")
        output_data["domains"].append(domain_output)
    
    # Add subdomains with descriptions
    for subdomain_id, subdomain in subdomains.items():
        subdomain_output = subdomain.copy()
        subdomain_output["description"] = descriptions_map.get(subdomain_id, "")
        output_data["subdomains"].append(subdomain_output)
    
    # Add tags with descriptions
    for tag in capability_tags:
        tag_id = f"{tag.get('type')}-{tag.get('original_value', '')}"
        tag_output = tag.copy()
        tag_output["description"] = descriptions_map.get(tag_id, "")
        output_data["tags"].append(tag_output)
    
    # Save to output file
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    logger.info(f"Finished generating descriptions. Output saved to: {output_file}")
    
    # Clean up temporary files
    if config.get("cleanup_temp", True):
        import shutil
        if temp_dir_descriptions.exists():
            shutil.rmtree(temp_dir_descriptions)
            logger.info(f"Cleaned up temporary directory: {temp_dir_descriptions}")
    
    return 0


def main():
    """
    Main function to run the translation pipeline.
    Reads configuration from article_writer/configs/tool_index_tags_translation.json
    """
    config_path = "article_writer/configs/tool_index_tags_translation.json"
    config = json.load(open(config_path, "r", encoding="utf-8"))
    
    # Translate tool_index_structure.json
    if config.get("translate_tool_index_structure", True):
        logger.info("Starting translation of tool_index_structure.json")
        translate_tool_index_structure(config)
    
    # Translate all_tags.json
    if config.get("translate_all_tags", True):
        logger.info("Starting translation of all_tags.json")
        translate_all_tags(config)
    
    # Generate descriptions for index tags
    if config.get("generate_index_tags_descriptions", False):
        logger.info("Starting generation of index tags descriptions")
        generate_index_tags_descriptions(config)
    
    logger.info("Finished all operations")
    return 0


if __name__ == "__main__":
    exit(main())

