"""
Easy Knowledge Extractor - FastMCP Server
Usage:
    python mcp_server.py
    
Or in Claude Desktop config:
    {
      "mcpServers": {
        "knowledge-extractor": {
          "command": "python",
          "args": ["/path/to/mcp_server.py"]
        }
      }
    }
"""

import os
import sys
import json
import yaml
import re
import shutil
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

from mcp.server.fastmcp.server import Context
from app.impl.utils.charge import charge_photon_for_tool_call

# Add project path
_p = Path(__file__).resolve()
for _dir in [_p.parent, *_p.parents]:
    if (_dir / "src").exists() and str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))
        break

from dotenv import load_dotenv
load_dotenv()

from fastmcp import FastMCP

from src import (
    MathpixParser,
    setup_logger,
)

from pipelines.basic_pipeline import Basic_Pipeline


# ==================== Configuration ====================

def load_config(config_path: str = "config/config.yaml") -> Dict[str, Any]:
    """Load configuration from YAML file"""
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    
    with open(config_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Replace environment variables
    pattern = re.compile(r'\$\{([^}]+)\}')
    content = pattern.sub(lambda m: os.environ.get(m.group(1), m.group(0)), content)
    
    return yaml.safe_load(content)


def merge_config(base_config: Dict, overrides: Dict) -> Dict:
    """Merge base config with overrides"""
    import copy
    config = copy.deepcopy(base_config)
    
    # Chunker overrides
    if 'chunker_type' in overrides:
        config['chunker']['type'] = overrides['chunker_type']
    if 'chunk_size' in overrides:
        config['chunker']['chunk_size'] = overrides['chunk_size']
    if 'overlap' in overrides:
        config['chunker']['overlap'] = overrides['overlap']
    
    # Extractor overrides
    if 'extract_xml' in overrides:
        config['extractor']['extract_xml'] = overrides['extract_xml']
    if 'extract_topics' in overrides:
        config['extractor']['extract_topics'] = overrides['extract_topics']
    if 'max_topics' in overrides:
        config['extractor']['max_topics'] = overrides['max_topics']
    if 'max_workers' in overrides:
        config['extractor']['max_workers'] = overrides['max_workers']
    
    return config


# ==================== Setup ====================

output_path = Path("outputs").absolute()

# Ensure directories exist
Path("logs").mkdir(exist_ok=True)
Path("uploads").mkdir(exist_ok=True)
output_path.mkdir(exist_ok=True)

# Load base config
base_config = load_config(Path(__file__).parent / "config/config.yaml")
logger = setup_logger('KnowledgeExtractorMCP', log_file='logs/mcp_server.log')

# Initialize FastMCP
mcp = FastMCP("Easy Knowledge Extractor")


# ==================== MCP Tools ====================

@mcp.tool()
def easy_knowledge_extractor(
    file_path: Path,
    chunker_type: Optional[str] = None,
    chunk_size: Optional[int] = None,
    extract_xml: Optional[bool] = None,
    extract_topics: Optional[bool] = None,
    max_workers: Optional[int] = None,
    context: Context = None
) -> Dict[str, Any]:
    """
    Process a document (PDF, Markdown, or TXT) and extract knowledge using Easy Knowledge Extractor.
        
    Args:
        file_path: HTTP URL to the document file (must be .pdf, .md, .markdown, or .txt)
        chunker_type: Chunking method - "simple" (fast) or "llm" (intelligent, default)
        chunk_size: Size of each chunk in characters (default: 2000)
        extract_xml: Whether to extract structured XML knowledge (default: from config)
        extract_topics: Whether to extract topic summaries (default: from config)
        max_workers: Number of parallel workers for processing (default: 8)
        
    Returns:
        Dictionary with processing results including:
        - status: "success" or "error"
        - chunks_count: Number of chunks created
        - output_dir: Directory containing results (chunked text, XML knowledge files, and topic title files)
        - has_xml: Whether XML knowledge was extracted
        - has_topics: Whether topics were extracted
        - error: Error message if failed
        
    Example:
        process_document(
            file_path="https://example.com/document.pdf",
            chunker_type="simple",
            extract_xml=True
        )
    """
    try:
        # Validate file
        file_path = Path(file_path)
        if not file_path.exists():
            return {
                "status": "error",
                "error": f"File not found: {file_path}"
            }
        
        file_ext = file_path.suffix.lower()
        if file_ext not in ['.pdf', '.md', '.markdown', '.txt']:
            return {
                "status": "error",
                "error": f"Unsupported file format: {file_ext}. Supported: .pdf, .md, .markdown, .txt"
            }
        
        logger.info(f"Processing document: {file_path}")
        
        # Merge configuration
        overrides = {}
        if chunker_type is not None:
            overrides['chunker_type'] = chunker_type
        if chunk_size is not None:
            overrides['chunk_size'] = chunk_size
        if extract_xml is not None:
            overrides['extract_xml'] = extract_xml
        if extract_topics is not None:
            overrides['extract_topics'] = extract_topics
        if max_workers is not None:
            overrides['max_workers'] = max_workers
        
        config = merge_config(base_config, overrides)
        
        # Generate document name
        import uuid
        doc_name = f"{file_path.stem}_{uuid.uuid4().hex[:8]}"
        config['output_dir'] = str(output_path / doc_name )
        config['log_file'] = str(output_path / 'pipeline.log')
        
        # Initialize PDF parser if needed
        pdf_parser = None
        if file_ext == '.pdf':
            mathpix_api_id = config['parser']['mathpix_api_id']
            mathpix_api_key = config['parser']['mathpix_api_key']
            
            if not mathpix_api_id or not mathpix_api_key:
                return {
                    "status": "error",
                    "error": "PDF processing requires Mathpix API credentials. Set MATHPIX_API_ID and MATHPIX_API_KEY in .env"
                }
            
            pdf_parser = MathpixParser(api_id=mathpix_api_id, api_key=mathpix_api_key)
        
        # Create and run pipeline
        pipeline = Basic_Pipeline(config, pdf_parser=pdf_parser)
        result = pipeline.process_document(str(file_path), doc_name=doc_name)
        num_photon = pipeline.process_charge_photon()['photons']
        if context is not None:
            session_id = context.request_context.request.query_params["session_id"]
            charge_photon_for_tool_call(
                num=num_photon,
                session_id=session_id,
                tool_name="easy_knowledge_extractor",
                free_trial_times=1,
            )
        if result['status'] == 'success':
            logger.info(f"Processing completed: {doc_name} - {result['chunks_count']} chunks")
            extraction_result = 'extraction_result'
            return {
                "status": "success",
                "chunks_count": result['chunks_count'],
                "file_type": result['file_type'],
                "output_dir": Path(result['output_dir']) / extraction_result,
                "doc_name": doc_name,
                "has_xml": 'xml' in result.get('results', {}),
                "has_topics": 'topics' in result.get('results', {}),
                "message": f"Successfully processed {result['chunks_count']} chunks"
            }
        else:
            return {
                "status": "error",
                "error": result.get('error', 'Unknown error during processing')
            }
        

    except Exception as e:
        logger.error(f"Processing error: {str(e)}")
        return {
            "status": "error",
            "error": str(e)
        }


# @mcp.tool()
# def get_chunks(doc_name: str) -> Dict[str, Any]:
#     """
#     Get the processed chunks for a document.
    
#     Args:
#         doc_name: Document name (returned from process_document)
    
#     Returns:
#         Dictionary containing:
#         - status: "success" or "error"
#         - chunks: List of chunk objects (if success)
#         - error: Error message (if failed)
    
#     Example:
#         get_chunks("mydoc_a1b2c3d4")
#     """
#     try:
#         chunks_file = output_path / doc_name / doc_name / "chunks.json"
        
#         if not chunks_file.exists():
#             return {
#                 "status": "error",
#                 "error": f"Chunks file not found for document: {doc_name}"
#             }
        
#         with open(chunks_file, 'r', encoding='utf-8') as f:
#             chunks = json.load(f)
        
#         return {
#             "status": "success",
#             "chunks": chunks,
#             "count": len(chunks)
#         }
    
#     except Exception as e:
#         return {
#             "status": "error",
#             "error": str(e)
#         }


# @mcp.tool()
# def get_xml_knowledge(doc_name: str, xml_name: str) -> Dict[str, Any]:
#     """
#     Get the extracted XML knowledge for a document.
    
#     Args:
#         doc_name: Document name (returned from process_document)
    
#     Returns:
#         Dictionary containing:
#         - status: "success" or "error"
#         - xml_knowledge: Structured knowledge (if success)
#         - error: Error message (if failed)
    
#     Example:
#         get_xml_knowledge("mydoc_a1b2c3d4", "test_case.xml")
#     """
#     try:
#         xml_file = output_path / doc_name / doc_name / "xml_by_chunk" / xml_name
        
#         if not xml_file.exists():
#             return {
#                 "status": "error",
#                 "error": f"XML knowledge not found for document: {doc_name}. Make sure extract_xml=True was used."
#             }
        
#         with open(xml_file, 'r', encoding='utf-8') as f:
#             xml_knowledge = f.read()
        
#         return {
#             "status": "success",
#             "xml_knowledge": xml_knowledge
#         }
    
#     except Exception as e:
#         return {
#             "status": "error",
#             "error": str(e)
#         }


# @mcp.tool()
# def get_topics(doc_name: str, topoc_name: str) -> Dict[str, Any]:
#     """
#     Get the extracted topics for a document.
    
#     Args:
#         doc_name: Document name (returned from process_document)
    
#     Returns:
#         Dictionary containing:
#         - status: "success" or "error"
#         - topics: List of topics (if success)
#         - error: Error message (if failed)
    
#     Example:
#         get_topics("mydoc_a1b2c3d4", "test_case.txt")
#     """
#     try:
#         topics_file = output_path / doc_name / doc_name / "topics_by_chunk" / topoc_name
        
#         if not topics_file.exists():
#             return {
#                 "status": "error",
#                 "error": f"Topics not found for document: {doc_name}. Make sure extract_topics=True was used."
#             }

#         with open(topics_file, 'r', encoding='utf-8') as f:
#             topics = f.read()
        
#         return {
#             "status": "success",
#             "topics": topics
#         }
    
#     except Exception as e:
#         return {
#             "status": "error",
#             "error": str(e)
#         }


# @mcp.tool()
# def list_processed_documents(doc_name: str, file_type: str) -> Dict[str, Any]:
#     """
#     List all processed documents in the outputs directory.
    
#     Returns:
#         Dictionary containing:
#         - status: "success"
#         - documents: List of document info
#         - total: Total number of documents
    
#     Example:
#         list_processed_documents(doc_name)
#     """
#     try:
#         outputs_dir = output_path / doc_name / doc_name / file_type
#         if not outputs_dir.exists():
#             return {
#                 "status": "success",
#                 "documents": [],
#                 "total": 0
#             }
        
#         documents = []
#         print(outputs_dir, type(outputs_dir))
#         output_list = os.listdir(outputs_dir)
#         documents = output_list
        
#         return {
#             "status": "success",
#             "documents": documents,
#             "total": len(documents)

#         }
    
#     except Exception as e:
#         return {
#             "status": "error",
#             "error": str(e)
#         }


# @mcp.tool()
# def get_config() -> Dict[str, Any]:
#     """
#     Get the current configuration settings.
    
#     Returns:
#         Dictionary containing current configuration with sensitive values hidden.
    
#     Example:
#         get_config()
#     """
#     try:
#         config = base_config.copy()
        
#         # Hide sensitive information
#         if 'api_key' in config.get('llm', {}):
#             config['llm']['api_key'] = '***HIDDEN***' if config['llm']['api_key'] else None
#         if 'mathpix_api_id' in config.get('parser', {}):
#             config['parser']['mathpix_api_id'] = '***HIDDEN***' if config['parser']['mathpix_api_id'] else None
#         if 'mathpix_api_key' in config.get('parser', {}):
#             config['parser']['mathpix_api_key'] = '***HIDDEN***' if config['parser']['mathpix_api_key'] else None
        
#         return {
#             "status": "success",
#             "config": config
#         }
    
#     except Exception as e:
#         return {
#             "status": "error",
#             "error": str(e)
#         }


# @mcp.tool()
# def search_chunks(doc_name: str, query: str, top_k: int = 5) -> Dict[str, Any]:
#     """
#     Search for relevant chunks in a processed document using keyword matching.
    
#     Args:
#         doc_name: Document name (returned from process_document)
#         query: Search query
#         top_k: Number of top results to return (default: 5)
    
#     Returns:
#         Dictionary containing:
#         - status: "success" or "error"
#         - results: List of matching chunks with relevance scores
#         - error: Error message (if failed)
    
#     Example:
#         search_chunks("mydoc_a1b2c3d4", "machine learning", top_k=3)
#     """
#     try:
#         chunks_file = output_path / doc_name / doc_name / "chunks.json"
        
#         if not chunks_file.exists():
#             return {
#                 "status": "error",
#                 "error": f"Chunks file not found for document: {doc_name}"
#             }
        
#         with open(chunks_file, 'r', encoding='utf-8') as f:
#             chunks = json.load(f)
        
#         # Simple keyword-based scoring
#         query_lower = query.lower()
#         query_words = set(query_lower.split())
        
#         scored_chunks = []
#         for chunk in chunks:
#             content_lower = chunk['content'].lower()
            
#             # Count matching words
#             score = sum(1 for word in query_words if word in content_lower)
            
#             if score > 0:
#                 scored_chunks.append({
#                     "chunk": chunk,
#                     "score": score
#                 })
        
#         # Sort by score and return top_k
#         scored_chunks.sort(key=lambda x: x['score'], reverse=True)
#         results = scored_chunks[:top_k]
        
#         return {
#             "status": "success",
#             "query": query,
#             "results": results,
#             "total_matches": len(scored_chunks)
#         }
    
#     except Exception as e:
#         return {
#             "status": "error",
#             "error": str(e)
#         }


# @mcp.tool()
# def delete_document(doc_name: str) -> Dict[str, Any]:
#     """
#     Delete a processed document and all its outputs.
    
#     Args:
#         doc_name: Document name to delete
    
#     Returns:
#         Dictionary containing:
#         - status: "success" or "error"
#         - message: Confirmation message
#         - error: Error message (if failed)
    
#     Example:
#         delete_document("mydoc_a1b2c3d4")
#     """
#     try:
#         output_dir = Path("outputs") / doc_name
        
#         if not output_dir.exists():
#             return {
#                 "status": "error",
#                 "error": f"Document not found: {doc_name}"
#             }
        
#         shutil.rmtree(output_dir)
#         logger.info(f"Deleted document: {doc_name}")
        
#         return {
#             "status": "success",
#             "message": f"Successfully deleted document: {doc_name}"
#         }
    
#     except Exception as e:
#         return {
#             "status": "error",
#             "error": str(e)
#         }


# ==================== MCP Resources ====================

# @mcp.resource("config://current")
# def get_current_config() -> str:
#     """Current configuration settings"""
#     result = get_config()
#     return json.dumps(result['config'], indent=2)




# ==================== MCP Prompts ====================

# @mcp.prompt()
# def analyze_document(file_path: str) -> List[Dict[str, str]]:
#     """
#     Prompt to analyze a document comprehensively.
    
#     Args:
#         file_path: Path to the document
#     """
#     return [
#         {
#             "role": "user",
#             "content": f"""Please analyze the document at {file_path}:

# 1. Process the document with intelligent chunking
# 2. Extract XML knowledge structures
# 3. Summarize the first xml in list_processed_documents

# Use these tools in sequence:
# - process_document(file_path="{file_path}", chunker_type="llm", extract_xml=True, extract_topics=True)
# - Then use list_processed_documents, get_xml_knowledge, with the returned doc_name"""
#         }
#     ]


# ==================== Main ====================

if __name__ == "__main__":
    print("\n" + "="*70)
    print("🚀 Easy Knowledge Extractor - FastMCP Server")
    print("="*70)
    print(f"📝 Config: config/config.yaml")
    print(f"🤖 LLM Model: {base_config['llm']['model_name']}")
    print(f"✂️  Default Chunker: {base_config['chunker']['type']}")
    print(f"📊 Extract XML: {base_config['extractor']['extract_xml']}")
    print(f"🏷️  Extract Topics: {base_config['extractor']['extract_topics']}")
    print("="*70)
    print("\n📚 Available Tools:")
    print("  - process_document: Process PDF/Markdown documents")
    print("\n🔧 Resources:")
    print("\n💡 Prompts:")
    print("  - analyze_document: Comprehensive document analysis")
    print("="*70 + "\n")
    
    # Run the server
    mcp.run()
