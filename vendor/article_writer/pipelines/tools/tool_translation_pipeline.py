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


def is_pure_string(value) -> bool:
    """Check if value is a pure string (not list, dict, etc.) and not empty."""
    return isinstance(value, str) and value.strip() != ""

dotenv.load_dotenv(override=True)

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"tool_translation_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)


async def translate_tool_pipeline(writer_agent: WriterAgent, config: Dict, input: Dict):
    """
    Translate tool_enhanced.json file, translating tool_profile, llm_detailed_description, 
    page_summary, and keypoints fields.
    
    Args:
        writer_agent: WriterAgent instance for translation
        config: Configuration dictionary with 'language' key
        input: Input dictionary with 'tool_file_path' and 'tool_name' keys
    """
    try:
        tool_file_path = input["tool_file_path"]
        tool_name = input["tool_name"]
        language = config.get("language", "Chinese")
        target_folder = Path(input.get("target_folder", config.get("target_folder", config.get("input_dir"))))
        
        # Create target directory if it doesn't exist
        target_folder.mkdir(parents=True, exist_ok=True)
        tool_target_dir = target_folder / tool_name
        tool_target_dir.mkdir(parents=True, exist_ok=True)
        
        # Output file path (can be same as input or different)
        output_file = tool_target_dir / f"{tool_name}_translated.json"
        
        # Check if already translated
        if output_file.exists() and not config.get("overwrite", False):
            logger.debug(
                f"[{threading.current_thread().name}] Translation already exists for {tool_name}, skipping"
            )
            return
        
        # Load tool data from enhanced JSON
        if not os.path.exists(tool_file_path):
            logger.error(f"[{threading.current_thread().name}] Tool file not found: {tool_file_path}")
            return
        
        with open(tool_file_path, "r", encoding="utf-8") as f:
            tool_data = json.load(f)
        
        logger.debug(
            f"[{threading.current_thread().name}] Translating {tool_name} to {language}"
        )
        
        # Get fields to translate
        tool_profile = tool_data.get("tool_profile", "")
        llm_detailed_description = tool_data.get("llm_detailed_description", "")
        page_summary = tool_data.get("page_summary", "")
        keypoints = tool_data.get("keypoints", "")
        
        # Initialize with original values as fallback
        translated_tool_profile = tool_profile
        translated_llm_detailed_description = llm_detailed_description
        translated_page_summary = page_summary
        translated_keypoints = keypoints
        
        # Combine all fields into XML structure for single translation call
        if tool_profile or llm_detailed_description or page_summary or keypoints:
            logger.debug(
                f"[{threading.current_thread().name}] Translating all fields together for {tool_name}"
            )
            
            # Create XML structure with all fields
            translation_input = {
                "tool_profile": tool_profile or "",
                "llm_detailed_description": llm_detailed_description or "",
                "page_summary": page_summary or "",
                "keypoints": keypoints or ""
            }
            input_xml = dict_to_xml(translation_input, root_tag="tool_translation", pretty_print=True)
            
            # Translate all fields in one call
            translated_xml = await writer_agent.translate(input_xml, language)
            
            if translated_xml is None:
                logger.error(f"[{threading.current_thread().name}] Failed to translate fields for {tool_name}")
            else:
                try:
                    # Parse translated XML to extract all fields
                    translated_dict = xml_to_dict_with_root(translated_xml, unwrap_default_root=False)
                    
                    # Extract translated fields
                    tool_translation = translated_dict.get("tool_translation", {})
                    if isinstance(tool_translation, dict):
                        translated_tool_profile = tool_translation.get("tool_profile", tool_profile)
                        translated_llm_detailed_description = tool_translation.get("llm_detailed_description", llm_detailed_description)
                        translated_page_summary = tool_translation.get("page_summary", page_summary)
                        translated_keypoints = tool_translation.get("keypoints", keypoints)
                    else:
                        # If structure is different, try to get values directly
                        logger.warning(f"[{threading.current_thread().name}] Unexpected XML structure, using fallback")
                except Exception as e:
                    logger.error(f"[{threading.current_thread().name}] Error parsing translated XML: {e}")
                    # Fallback to original values
        
        # Create translated tool data
        translated_tool_data = tool_data.copy()
        translated_tool_data["tool_profile"] = translated_tool_profile
        translated_tool_data["llm_detailed_description"] = translated_llm_detailed_description
        translated_tool_data["page_summary"] = translated_page_summary
        translated_tool_data["keypoints"] = translated_keypoints
        
        # Check if required fields are pure strings
        fields_to_check = {
            "tool_profile": translated_tool_profile,
            "page_summary": translated_page_summary,
            "llm_detailed_description": translated_llm_detailed_description,
            "keypoints": translated_keypoints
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
            output_file = tool_target_dir / "invalid.json"
            logger.warning(
                f"[{threading.current_thread().name}] Invalid fields detected: {invalid_fields}. "
                f"Saving to {output_file.name} instead of {tool_name}_translated.json"
            )
        else:
            output_file = tool_target_dir / f"{tool_name}_translated.json"
        
        # Save translated JSON file
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(translated_tool_data, f, indent=2, ensure_ascii=False)
        
        if invalid_fields:
            logger.warning(
                f"[{threading.current_thread().name}] Saved invalid JSON to {output_file.name} due to invalid fields: {invalid_fields}"
            )
        else:
            logger.debug(
                f"[{threading.current_thread().name}] Successfully translated {tool_name} to {language}"
            )
        
    except Exception as e:
        logger.error(f"[{threading.current_thread().name}] Error translating tool: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return
    return


def main():
    """
    Main function to run the tool translation pipeline.
    Reads configuration from article_writer/configs/tool_translation.json
    """
    writer_agent = WriterAgent()
    config_path = "article_writer/configs/tool_translation.json"
    config = json.load(open(config_path, "r", encoding="utf-8"))
    
    input_dir = Path(config["input_dir"])
    target_folder = Path(config.get("target_folder", input_dir))
    
    if not input_dir.exists():
        logger.error(f"Input directory not found: {input_dir}")
        return 1
    
    # Create output directory if it doesn't exist
    target_folder.mkdir(parents=True, exist_ok=True)
    
    # Find all tool directories (each tool has its own folder with enhanced JSON file inside)
    tool_dirs = [d for d in input_dir.iterdir() if d.is_dir() and d.name != "_summary"]
    
    logger.info(f"Found {len(tool_dirs)} tool directories to process")
    
    # Prepare inputs
    all_inputs = []
    for tool_dir in tool_dirs:
        tool_name = tool_dir.name  # Directory name is the tool name
        enhanced_json_file = tool_dir / f"{tool_name}_enhanced.json"  # Enhanced JSON file
        
        if not enhanced_json_file.exists():
            logger.warning(f"Enhanced JSON file not found: {enhanced_json_file}, skipping")
            continue
        
        # Check if already translated
        translated_file = target_folder / tool_name / f"{tool_name}_translated.json"
        if translated_file.exists():
            logger.debug(f"Skipping {tool_name} - already translated")
            continue
        
        input_data = {
            "tool_file_path": str(enhanced_json_file),
            "tool_name": tool_name,
            "target_folder": config.get("target_folder", input_dir)
        }
        all_inputs.append(input_data)
    
    logger.info(f"Collected {len(all_inputs)} tools to translate")
    
    if len(all_inputs) == 0:
        logger.info("No tools to translate")
        return 0
    
    # Run jobs using scheduler
    run_jobs(writer_agent, config, all_inputs, translate_tool_pipeline, config.get('n_workers', 1), None)
    
    logger.info("Finished translating all tools")
    return 0


if __name__ == "__main__":
    exit(main())
