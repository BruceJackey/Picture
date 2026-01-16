import os
import json
import logging
from pathlib import Path
from typing import List, Dict, Set, Tuple
import dotenv
from datetime import datetime

from upload.db_manager import DatabaseManager
from article_writer.tools.literature_api import literature_api
from article_writer.utils.logging_config import setup_logging
from article_writer.agents.writer_agent import LANGUAGE_CODE_MAP

dotenv.load_dotenv(override=True)

# Set up logging
logger = setup_logging(
    log_level="INFO",
    log_file=f"tool_update_taxon_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log",
    console_output=True,
    file_output=True
)

# Language code for English
ENGLISH_LANGUAGE = "English"  # Will be converted to "en-US" using LANGUAGE_CODE_MAP


def load_vectorized_records(state_file: Path) -> Tuple[Set[int], Set[str]]:
    """Load already vectorized tag_ids and node_ids from state file."""
    if not state_file.exists():
        return set(), set()
    
    try:
        with open(state_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            tag_ids = set(data.get("tag_ids", []))
            node_ids = set(data.get("node_ids", []))
            logger.info(f"Loaded {len(tag_ids)} vectorized tag_ids and {len(node_ids)} vectorized node_ids from state file")
            return tag_ids, node_ids
    except Exception as e:
        logger.error(f"Error loading state file: {e}")
        return set(), set()


def save_vectorized_records(state_file: Path, tag_ids: Set[int], node_ids: Set[str]):
    """Save vectorized tag_ids and node_ids to state file."""
    try:
        data = {
            "tag_ids": sorted(list(tag_ids)),
            "node_ids": sorted(list(node_ids))
        }
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        logger.info(f"Saved {len(tag_ids)} tag_ids and {len(node_ids)} node_ids to state file")
    except Exception as e:
        logger.error(f"Error saving state file: {e}")


def query_domain_subdomain_nodes(db_manager: DatabaseManager, language: str) -> List[Dict]:
    """Query all domain and subdomain nodes with their descriptions from database."""
    logger.info(f"Querying domain and subdomain nodes (language: {language})...")
    
    sql_query = """
    SELECT DISTINCT
        ti.node_id,
        ti.node_type,
        tii.node_description
    FROM tool_index ti
    INNER JOIN tool_index_info tii 
        ON ti.node_id = tii.node_id
    WHERE ti.node_type IN ('domain', 'subdomain')
        AND ti.is_deleted = 0
        AND tii.language = %s
        AND tii.is_deleted = 0
        AND tii.node_description IS NOT NULL
        AND tii.node_description != ''
    ORDER BY ti.node_type, ti.node_id
    """
    
    try:
        cursor = db_manager.conn.cursor(dictionary=True)
        cursor.execute(sql_query, (language,))
        results = cursor.fetchall()
        cursor.close()
        
        logger.info(f"Found {len(results)} domain/subdomain nodes with descriptions")
        return results
    except Exception as e:
        logger.error(f"Error querying domain/subdomain nodes: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return []


def query_capability_tags(db_manager: DatabaseManager, language: str) -> List[Dict]:
    """Query all capability tags with their descriptions from database."""
    logger.info(f"Querying capability tags (language: {language})...")
    
    sql_query = """
    SELECT DISTINCT
        t.id AS tag_id,
        t.type,
        t.original_value,
        ti.tag_description
    FROM tags t
    INNER JOIN tag_info ti 
        ON t.id = ti.tag_id
    WHERE t.type = 'capability'
        AND t.is_deleted = 0
        AND ti.language = %s
        AND ti.is_deleted = 0
        AND ti.tag_description IS NOT NULL
        AND ti.tag_description != ''
    ORDER BY t.id
    """
    
    try:
        cursor = db_manager.conn.cursor(dictionary=True)
        cursor.execute(sql_query, (language,))
        results = cursor.fetchall()
        cursor.close()
        
        logger.info(f"Found {len(results)} capability tags with descriptions")
        return results
    except Exception as e:
        logger.error(f"Error querying capability tags: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return []


def batch_vectorize(
    api: literature_api,
    tag_ids: List[int],
    node_ids: List[str],
    batch_size: int = 100
) -> Tuple[List[int], List[str]]:
    """
    Batch vectorize tags and nodes. 
    The API accepts both tag_ids and node_ids in a single call.
    We process them together to maximize efficiency.
    Returns lists of successfully vectorized IDs.
    """
    successful_tag_ids = []
    successful_node_ids = []
    
    # Combine tag_ids and node_ids into batches
    # Process them together since the API accepts both lists
    total_items = len(tag_ids) + len(node_ids)
    if total_items == 0:
        return successful_tag_ids, successful_node_ids
    
    # Calculate batches - we'll process tags and nodes together
    total_batches = (total_items + batch_size - 1) // batch_size
    
    # Process tag_ids in batches
    tag_batch_num = 0
    for i in range(0, len(tag_ids), batch_size):
        batch_tag_ids = tag_ids[i:i + batch_size]
        tag_batch_num += 1
        
        logger.info(
            f"Processing tag batch {tag_batch_num}: "
            f"{len(batch_tag_ids)} tags"
        )
        
        try:
            # Call API with tag batch and empty node list
            response = api.taxon_vectorize(batch_tag_ids, [])
            
            if response and response.get("code") == 0:
                successful_tag_ids.extend(batch_tag_ids)
                logger.info(
                    f"Tag batch {tag_batch_num} successful: "
                    f"{len(batch_tag_ids)} tags vectorized"
                )
            else:
                logger.error(
                    f"Tag batch {tag_batch_num} failed: {response}"
                )
        except Exception as e:
            logger.error(f"Error vectorizing tag batch {tag_batch_num}: {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    # Process node_ids in batches
    node_batch_num = 0
    for i in range(0, len(node_ids), batch_size):
        batch_node_ids = node_ids[i:i + batch_size]
        node_batch_num += 1
        
        logger.info(
            f"Processing node batch {node_batch_num}: "
            f"{len(batch_node_ids)} nodes"
        )
        
        try:
            # Call API with node batch and empty tag list
            response = api.taxon_vectorize([], batch_node_ids)
            
            if response and response.get("code") == 0:
                successful_node_ids.extend(batch_node_ids)
                logger.info(
                    f"Node batch {node_batch_num} successful: "
                    f"{len(batch_node_ids)} nodes vectorized"
                )
            else:
                logger.error(
                    f"Node batch {node_batch_num} failed: {response}"
                )
        except Exception as e:
            logger.error(f"Error vectorizing node batch {node_batch_num}: {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    return successful_tag_ids, successful_node_ids


def main():
    """Main function to vectorize tool taxonomy tags and nodes."""
    # Configuration
    language_name = ENGLISH_LANGUAGE
    language_code = LANGUAGE_CODE_MAP.get(language_name, "en-US")
    state_file = Path("tool_taxon_vectorized_state.json")
    batch_size = 100  # Number of items per batch
    
    db_manager = DatabaseManager()
    
    try:
        # Initialize API
        api = literature_api()
        
        # Load already vectorized records
        vectorized_tag_ids, vectorized_node_ids = load_vectorized_records(state_file)
        
        # Query domain/subdomain nodes
        nodes = query_domain_subdomain_nodes(db_manager, language_code)
        node_ids_to_vectorize = [
            node["node_id"] 
            for node in nodes 
            if node["node_id"] not in vectorized_node_ids
        ]
        
        # Query capability tags
        tags = query_capability_tags(db_manager, language_code)
        tag_ids_to_vectorize = [
            tag["tag_id"] 
            for tag in tags 
            if tag["tag_id"] not in vectorized_tag_ids
        ]
        
        logger.info(
            f"Found {len(node_ids_to_vectorize)} nodes and {len(tag_ids_to_vectorize)} tags to vectorize "
            f"(skipping {len(vectorized_node_ids)} already vectorized nodes and {len(vectorized_tag_ids)} already vectorized tags)"
        )
        
        if not node_ids_to_vectorize and not tag_ids_to_vectorize:
            logger.info("No new items to vectorize. All done!")
            return 0
        
        # Batch vectorize
        successful_tag_ids, successful_node_ids = batch_vectorize(
            api,
            tag_ids_to_vectorize,
            node_ids_to_vectorize,
            batch_size=batch_size
        )
        
        # Update state file
        if successful_tag_ids or successful_node_ids:
            updated_tag_ids = vectorized_tag_ids.union(set(successful_tag_ids))
            updated_node_ids = vectorized_node_ids.union(set(successful_node_ids))
            save_vectorized_records(state_file, updated_tag_ids, updated_node_ids)
            
            logger.info(
                f"Vectorization complete: "
                f"{len(successful_tag_ids)}/{len(tag_ids_to_vectorize)} tags, "
                f"{len(successful_node_ids)}/{len(node_ids_to_vectorize)} nodes"
            )
        else:
            logger.warning("No items were successfully vectorized")
        
    except Exception as e:
        logger.error(f"Error in main: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1
    finally:
        db_manager.close()
    
    return 0


if __name__ == "__main__":
    exit(main())

