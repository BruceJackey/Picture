"""
Pipeline for matching tools with subdomain and capability tags using taxonomy search.

Step 1: Download tools from database with tool_id, tool_unique_key, English keypoints, and general tags.
"""

import json
import sys
from typing import List, Dict, Optional
from pathlib import Path
from datetime import datetime
import dotenv

from upload.db_manager import DatabaseManager
from article_writer.tools.literature_api import literature_api
from article_writer.utils.logging_config import setup_logging
from article_writer.agents.writer_agent import LANGUAGE_CODE_MAP

dotenv.load_dotenv(override=True)

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"tool_taxon_update_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)


def load_config(config_path: str) -> Dict:
    """
    Load configuration from JSON file.
    
    Args:
        config_path: Path to config file
    
    Returns:
        Configuration dictionary
    """
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        logger.info(f"Loaded config from {config_path}")
        return config
    except FileNotFoundError:
        logger.error(f"Config file not found: {config_path}")
        raise
    except json.JSONDecodeError as e:
        logger.error(f"Error parsing config file: {e}")
        raise


def download_tools_from_db(
    db_manager: DatabaseManager,
    tool_unique_keys: Optional[List[str]] = None,
    output_file: Optional[str] = None
) -> List[Dict]:
    """
    Download tools from database with tool_id, tool_unique_key, English keypoints, and general tags.
    
    Args:
        db_manager: DatabaseManager instance
        tool_unique_keys: Optional list of tool unique keys to filter. If None, download all tools.
        output_file: Optional path to save the downloaded data as JSON
    
    Returns:
        List of dictionaries containing tool data:
        {
            "tool_id": int,
            "tool_unique_key": str,
            "keypoints": str,  # English keypoints
            "general_tags": List[str]  # List of general tag display names
        }
    """
    cursor = db_manager.conn.cursor(dictionary=True)
    
    try:
        # Build query for tools
        if tool_unique_keys:
            placeholders = ', '.join(['%s'] * len(tool_unique_keys))
            tools_query = f"""
                SELECT id, tool_unique_key
                FROM tools
                WHERE is_deleted = 0
                AND tool_unique_key IN ({placeholders})
            """
            cursor.execute(tools_query, tuple(tool_unique_keys))
        else:
            tools_query = """
                SELECT id, tool_unique_key
                FROM tools
                WHERE is_deleted = 0
            """
            cursor.execute(tools_query)
        
        tools = cursor.fetchall()
        logger.info(f"Found {len(tools)} tools in database")
        
        if not tools:
            logger.warning("No tools found in database")
            return []
        
        # Get tool IDs for further queries
        tool_ids = [tool['id'] for tool in tools]
        tool_id_to_unique_key = {tool['id']: tool['tool_unique_key'] for tool in tools}
        
        # Query English keypoints from tool_info
        placeholders = ', '.join(['%s'] * len(tool_ids))
        keypoints_query = f"""
            SELECT tool_id, key_points
            FROM tool_info
            WHERE tool_id IN ({placeholders})
            AND language IN ('en', 'en-US')
            AND is_deleted = 0
        """
        cursor.execute(keypoints_query, tuple(tool_ids))
        keypoints_data = cursor.fetchall()
        
        # Create mapping: tool_id -> keypoints
        tool_id_to_keypoints = {}
        for row in keypoints_data:
            tool_id = row['tool_id']
            keypoints = row['key_points']
            # Use the first available English keypoints
            if tool_id not in tool_id_to_keypoints and keypoints:
                tool_id_to_keypoints[tool_id] = keypoints
        
        logger.info(f"Found keypoints for {len(tool_id_to_keypoints)} tools")
        
        # Query general tags from tool_tags and tag_info
        tags_query = f"""
            SELECT tt.tool_id, ti.tag_display_name
            FROM tool_tags tt
            INNER JOIN tags t ON tt.tag_id = t.id
            INNER JOIN tag_info ti ON t.id = ti.tag_id
            WHERE tt.tool_id IN ({placeholders})
            AND tt.type = 'general'
            AND tt.is_deleted = 0
            AND t.is_deleted = 0
            AND ti.is_deleted = 0
            AND ti.language IN ('en', 'en-US')
        """
        cursor.execute(tags_query, tuple(tool_ids))
        tags_data = cursor.fetchall()
        
        # Create mapping: tool_id -> list of general tags
        tool_id_to_tags = {}
        for row in tags_data:
            tool_id = row['tool_id']
            tag_name = row['tag_display_name']
            if tool_id not in tool_id_to_tags:
                tool_id_to_tags[tool_id] = []
            if tag_name:
                tool_id_to_tags[tool_id].append(tag_name)
        
        logger.info(f"Found general tags for {len(tool_id_to_tags)} tools")
        
        # Combine all data
        result = []
        for tool_id, tool_unique_key in tool_id_to_unique_key.items():
            tool_data = {
                "tool_id": tool_id,
                "tool_unique_key": tool_unique_key,
                "keypoints": tool_id_to_keypoints.get(tool_id, ""),
                "general_tags": tool_id_to_tags.get(tool_id, [])
            }
            result.append(tool_data)
        
        # Log statistics
        tools_with_keypoints = sum(1 for t in result if t['keypoints'])
        tools_with_tags = sum(1 for t in result if t['general_tags'])
        logger.info(f"Statistics:")
        logger.info(f"  Total tools: {len(result)}")
        logger.info(f"  Tools with keypoints: {tools_with_keypoints}")
        logger.info(f"  Tools with general tags: {tools_with_tags}")
        
        # Save to file if specified
        if output_file:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved tools data to {output_path}")
        
        return result
        
    except Exception as e:
        logger.error(f"Error downloading tools from database: {e}")
        raise
    finally:
        cursor.close()


def query_subdomain_nodes(db_manager: DatabaseManager, language: str) -> List[Dict]:
    """
    Query all subdomain nodes from database.
    
    Args:
        db_manager: DatabaseManager instance
        language: Language code (e.g., 'en-US')
    
    Returns:
        List of dictionaries with node_id and node_type
    """
    sql_query = """
    SELECT DISTINCT
        ti.node_id,
        ti.node_type
    FROM tool_index ti
    WHERE ti.node_type = 'subdomain'
        AND ti.is_deleted = 0
    ORDER BY ti.node_id
    """
    
    try:
        cursor = db_manager.conn.cursor(dictionary=True)
        cursor.execute(sql_query)
        results = cursor.fetchall()
        cursor.close()
        
        logger.info(f"Found {len(results)} subdomain nodes")
        return results
    except Exception as e:
        logger.error(f"Error querying subdomain nodes: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return []


def query_capability_tags(db_manager: DatabaseManager, language: str) -> List[Dict]:
    """
    Query all capability tags from database.
    
    Args:
        db_manager: DatabaseManager instance
        language: Language code (e.g., 'en-US')
    
    Returns:
        List of dictionaries with tag_id
    """
    sql_query = """
    SELECT DISTINCT
        t.id AS tag_id
    FROM tags t
    WHERE t.type = 'capability'
        AND t.is_deleted = 0
    ORDER BY t.id
    """
    
    try:
        cursor = db_manager.conn.cursor(dictionary=True)
        cursor.execute(sql_query)
        results = cursor.fetchall()
        cursor.close()
        
        logger.info(f"Found {len(results)} capability tags")
        return results
    except Exception as e:
        logger.error(f"Error querying capability tags: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return []


def convert_general_tags_to_keywords(general_tags: List[str]) -> Dict[str, float]:
    """
    Convert general tags list to keywords dictionary format.
    
    Args:
        general_tags: List of general tag names
    
    Returns:
        Dictionary mapping tag names to weights (default weight: 1.0)
    """
    return {tag: 1.0 for tag in general_tags if tag}


def match_tool_with_taxonomy(
    api: literature_api,
    tool: Dict,
    similarity_threshold: float = 0.4,
    hybrid_search_k: int = 200
) -> Dict:
    """
    Match a tool with subdomain and capability tags using hybrid search and similarity.
    
    Args:
        api: literature_api instance
        tool: Tool dictionary with tool_id, tool_unique_key, keypoints, general_tags
        similarity_threshold: Minimum relevance score threshold
        hybrid_search_k: Number of results to retrieve from hybrid search
    
    Returns:
        Dictionary with matched subdomains and capabilities:
        {
            "tool_id": int,
            "tool_unique_key": str,
            "matched_subdomains": [{"node_id": str, "score": float}, ...],
            "matched_capabilities": [{"tag_id": int, "score": float}, ...],
            "subdomain_count": int,
            "capability_count": int
        }
    """
    tool_id = tool["tool_id"]
    tool_unique_key = tool["tool_unique_key"]
    keypoints = tool.get("keypoints", "")
    general_tags = tool.get("general_tags", [])
    
    # Convert general tags to keywords format
    keywords = convert_general_tags_to_keywords(general_tags)
    
    # Prepare text input (use keypoints if available)
    text = keypoints if keypoints else ""
    
    if not text and not keywords:
        logger.warning(f"Tool {tool_unique_key} (ID: {tool_id}) has no keypoints or general tags, skipping")
        return {
            "tool_id": tool_id,
            "tool_unique_key": tool_unique_key,
            "matched_subdomains": [],
            "matched_capabilities": [],
            "subdomain_count": 0,
            "capability_count": 0
        }
    
    matched_subdomains = []
    matched_capabilities = []
    
    # Step 1: Use hybrid search to find candidates
    try:
        hybrid_response = api.taxon_hybrid_search(text, keywords, hybrid_search_k)
        
        if hybrid_response and hybrid_response.get("code") == 0:
            data = hybrid_response.get("data", {})
            
            # Extract subdomains with score >= threshold
            subdomains = data.get("subdomains", [])
            for subdomain in subdomains:
                score = subdomain.get("score", 0.0)
                if score >= similarity_threshold:
                    matched_subdomains.append({
                        "node_id": subdomain.get("node_id", ""),
                        "score": score
                    })
            
            # Extract capabilities with score >= threshold
            capabilities = data.get("capabilities", [])
            for capability in capabilities:
                score = capability.get("score", 0.0)
                if score >= similarity_threshold:
                    matched_capabilities.append({
                        "tag_id": capability.get("tag_id", 0),
                        "score": score
                    })
            
            logger.debug(
                f"Tool {tool_unique_key}: Found {len(matched_subdomains)} subdomains "
                f"and {len(matched_capabilities)} capabilities from hybrid search"
            )
        else:
            logger.warning(f"Hybrid search failed for tool {tool_unique_key}: {hybrid_response}")
    
    except Exception as e:
        logger.error(f"Error in hybrid search for tool {tool_unique_key}: {e}")
        import traceback
        logger.error(traceback.format_exc())
    
    # Sort by score descending
    matched_subdomains.sort(key=lambda x: x["score"], reverse=True)
    matched_capabilities.sort(key=lambda x: x["score"], reverse=True)
    
    return {
        "tool_id": tool_id,
        "tool_unique_key": tool_unique_key,
        "matched_subdomains": matched_subdomains,
        "matched_capabilities": matched_capabilities,
        "subdomain_count": len(matched_subdomains),
        "capability_count": len(matched_capabilities)
    }


def run_matching_pipeline(
    tools: List[Dict],
    config: Dict,
    db_manager: DatabaseManager
) -> List[Dict]:
    """
    Run matching pipeline for all tools.
    
    Args:
        tools: List of tool dictionaries from step 1
        config: Configuration dictionary
        db_manager: DatabaseManager instance
    
    Returns:
        List of matching results for each tool
    """
    similarity_threshold = config.get("similarity_threshold", 0.5)
    hybrid_search_k = config.get("hybrid_search_k", 200)
    language_code = LANGUAGE_CODE_MAP.get("English", "en-US")
    
    # Initialize API
    api = literature_api()
    
    # Query all subdomain nodes and capability tags (for reference, not used in matching)
    subdomain_nodes = query_subdomain_nodes(db_manager, language_code)
    capability_tags = query_capability_tags(db_manager, language_code)
    
    logger.info(f"Starting matching for {len(tools)} tools")
    logger.info(f"Similarity threshold: {similarity_threshold}, Hybrid search k: {hybrid_search_k}")
    logger.info(f"Total subdomains available: {len(subdomain_nodes)}, Total capabilities available: {len(capability_tags)}")
    
    results = []
    for idx, tool in enumerate(tools, 1):
        if idx % 10 == 0:
            logger.info(f"Processing tool {idx}/{len(tools)}: {tool.get('tool_unique_key')}")
        
        matching_result = match_tool_with_taxonomy(
            api=api,
            tool=tool,
            similarity_threshold=similarity_threshold,
            hybrid_search_k=hybrid_search_k
        )
        results.append(matching_result)
    
    # Calculate statistics
    total_subdomains = sum(r["subdomain_count"] for r in results)
    total_capabilities = sum(r["capability_count"] for r in results)
    tools_with_subdomains = sum(1 for r in results if r["subdomain_count"] > 0)
    tools_with_capabilities = sum(1 for r in results if r["capability_count"] > 0)
    
    logger.info("Matching Statistics:")
    logger.info(f"  Total tools processed: {len(results)}")
    logger.info(f"  Tools with matched subdomains: {tools_with_subdomains}")
    logger.info(f"  Tools with matched capabilities: {tools_with_capabilities}")
    logger.info(f"  Total matched subdomains: {total_subdomains}")
    logger.info(f"  Total matched capabilities: {total_capabilities}")
    logger.info(f"  Average subdomains per tool: {total_subdomains / len(results) if results else 0:.2f}")
    logger.info(f"  Average capabilities per tool: {total_capabilities / len(results) if results else 0:.2f}")
    
    return results


def run_download_tools_pipeline(config: Dict) -> List[Dict]:
    """
    Main pipeline function to download tools from database.
    
    Args:
        config_path: Path to configuration file
    
    Returns:
        List of tool dictionaries
    """
    # Get output file path from config
    output_file = config.get("tools_data_file")
    tool_unique_keys = config.get("tool_unique_keys")  # None means download all
    
    # Ensure output directory exists
    output_dir = Path(config.get("output_dir", "tools_data_all/tool_taxon_matching"))
    output_dir.mkdir(parents=True, exist_ok=True)
    
    db_manager = DatabaseManager()
    
    try:
        # Download tools from database
        tools = download_tools_from_db(
            db_manager=db_manager,
            tool_unique_keys=tool_unique_keys,
            output_file=output_file
        )
        
        logger.info(f"Downloaded {len(tools)} tools")
        logger.info(f"Output saved to: {output_file}")
        
        return tools
        
    finally:
        db_manager.close()


def run_step2_matching_pipeline(config: Dict) -> List[Dict]:
    """
    Step 2: Match tools with subdomain and capability tags.
    
    Args:
        config: Configuration dictionary
    
    Returns:
        List of matching results
    """
    # Load tools data from step 1
    tools_data_file = config.get("tools_data_file")
    if not tools_data_file:
        raise ValueError("tools_data_file not specified in config")
    
    tools_data_path = Path(tools_data_file)
    if not tools_data_path.exists():
        raise FileNotFoundError(f"Tools data file not found: {tools_data_file}. Please run step 1 first.")
    
    with open(tools_data_path, 'r', encoding='utf-8') as f:
        tools = json.load(f)
    
    logger.info(f"Loaded {len(tools)} tools from {tools_data_file}")
    
    db_manager = DatabaseManager()
    
    try:
        # Run matching pipeline
        matching_results = run_matching_pipeline(tools, config, db_manager)
        
        # Save matching results
        matching_results_file = config.get("matching_results_file")
        if matching_results_file:
            output_path = Path(matching_results_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(matching_results, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved matching results to {output_path}")
        
        return matching_results
        
    finally:
        db_manager.close()


def main():
    """
    Main function to run the pipeline.
    """
    config_path = "article_writer/configs/tool_taxon_update.json"
    config = load_config(config_path)
    
    # Step 1: Download tools
    tools = run_download_tools_pipeline(config)
    logger.info(f"Step 1 completed: Downloaded {len(tools)} tools")
    
    # Step 2: Match tools with taxonomy
    matching_results = run_step2_matching_pipeline(config)
    logger.info(f"Step 2 completed: Matched {len(matching_results)} tools")


if __name__ == "__main__":
    # Get config_path from command line argument if provided, otherwise use default
    main()

