"""
Doc Knowledge Extractor

A comprehensive toolkit for extracting structured knowledge from documents
using LLM-powered analysis.
"""

__version__ = "0.1.0"  

from .utils.data_structure import (
    DocumentChunk,
    HierarchicalSection,
    KnowledgePoint,
    TokenUsage,
    ExtractionResult
)

from .llm.base_client import BaseLLMClient
from .llm.openai_client import AzureOpenAIClient, OpenAIClient

from .parser.base_parser import BaseParser
from .parser.mathpix_parser import MathpixParser

from .chunker.base_chunker import BaseChunker
from .chunker.simple_chunker import SimpleChunker
from .chunker.llm_chunker import LLMChunker

from .extractor.base_extractor import BaseExtractor
from .extractor.xml_extractor import XMLExtractor
from .extractor.topic_extractor import TopicExtractor
from .extractor.node_extractor import NodeExtractor

from .utils.logger import setup_logger
from .utils.file_utils import save_to_json, load_from_json

__all__ = [  
    # Models
    'DocumentChunk',
    'HierarchicalSection',
    'KnowledgePoint',
    'TokenUsage',
    'ExtractionResult',
    
    # LLM Clients
    'BaseLLMClient',
    'AzureOpenAIClient',
    'OpenAIClient',
    
    # Parsers
    'BaseParser',
    'MathpixParser',
    
    # Chunkers
    'BaseChunker',
    'SimpleChunker',
    'LLMChunker',
    
    # Extractors
    'BaseExtractor',
    'XMLExtractor',
    'TopicExtractor',
    'NodeExtractor',    
    # Utils
    'setup_logger',
    'save_to_json',
    'load_from_json',
]