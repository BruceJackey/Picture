"""
Overall pipeline for tool processing:
1. Preprocess: Extract and cluster tools, generate tool_index_structure.json and all_tags.json
2. Index/Tags Translation: Translate tool_index_structure.json and all_tags.json
3. Description: Generate tool descriptions with problems and enhanced JSON
4. Translation: Translate tool descriptions from English to Chinese
"""

import json
from datetime import datetime

from article_writer.utils.logging_config import setup_logging
from article_writer.pipelines.tools.tools_preprocess import main as preprocess_main
from article_writer.pipelines.tools.tool_index_tags_translation_pipeline import main as index_tags_translation_main
from article_writer.pipelines.tools.tool_description_pipeline import main as description_main
from article_writer.pipelines.tools.tool_translation_pipeline import main as translation_main

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"overall_tool_pipeline_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log",
    console_output=True,
    file_output=True
)


def run_step(step_name: str, step_func, skip: bool = False):
    """
    Run a pipeline step with error handling.
    
    Args:
        step_name: Name of the step for logging
        step_func: Function to execute
        skip: If True, skip this step
    """
    if skip:
        logger.info(f"Skipping step: {step_name}")
        return 0
    
    logger.info(f"=" * 80)
    logger.info(f"Starting step: {step_name}")
    logger.info(f"=" * 80)
    
    try:
        result = step_func()
        
        if result is None or result == 0:
            logger.info(f"✓ Step completed successfully: {step_name}")
            return 0
        else:
            logger.error(f"✗ Step failed with return code {result}: {step_name}")
            return result
    except Exception as e:
        logger.error(f"✗ Step failed with exception: {step_name}")
        logger.error(f"Error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1


def main():
    """
    Main function to run the overall tool processing pipeline.
    Reads configuration from article_writer/configs/overall_tool_pipeline.json
    """
    config_path = "article_writer/configs/overall_tool_pipeline.json"
    
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        logger.error(f"Config file not found: {config_path}")
        logger.info("Creating default config file...")
        # Create default config
        default_config = {
            "skip_preprocess": False,
            "skip_index_tags_translation": False,
            "skip_description": False,
            "skip_translation": False,
            "preprocess_config": "article_writer/configs/process_tools.json",
            "index_tags_translation_config": "article_writer/configs/tool_index_tags_translation.json",
            "description_config": "article_writer/configs/tool_description.json",
            "translation_config": "article_writer/configs/tool_translation.json"
        }
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(default_config, f, indent=2, ensure_ascii=False)
        logger.info(f"Default config created at {config_path}. Please review and run again.")
        return 1
    
    logger.info("=" * 80)
    logger.info("Starting Overall Tool Processing Pipeline")
    logger.info("=" * 80)
    
    # Step 1: Preprocess
    result = run_step(
        "Preprocess (Extract and Cluster Tools)",
        preprocess_main,
        skip=config.get("skip_preprocess", False)
    )
    if result != 0:
        logger.error("Pipeline stopped due to preprocess failure")
        return result
    
    # Step 2: Index/Tags Translation
    result = run_step(
        "Index/Tags Translation",
        index_tags_translation_main,
        skip=config.get("skip_index_tags_translation", False)
    )
    if result != 0:
        logger.error("Pipeline stopped due to index/tags translation failure")
        return result
    
    # Step 3: Description Generation
    result = run_step(
        "Tool Description Generation",
        description_main,
        skip=config.get("skip_description", False)
    )
    if result != 0:
        logger.error("Pipeline stopped due to description generation failure")
        return result
    
    # Step 4: Translation
    result = run_step(
        "Tool Description Translation",
        translation_main,
        skip=config.get("skip_translation", False)
    )
    if result != 0:
        logger.error("Pipeline stopped due to translation failure")
        return result
    
    logger.info("=" * 80)
    logger.info("All pipeline steps completed successfully!")
    logger.info("=" * 80)
    
    return 0


if __name__ == "__main__":
    exit(main())

