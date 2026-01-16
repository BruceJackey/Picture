from abc import ABC, abstractmethod
from typing import List
import logging

from ..utils.data_structure import DocumentChunk


class BaseChunker(ABC):
    """Base class for document chunker"""
    
    def __init__(self, name: str = "BaseChunker"):
        self.name = name
        self.logger = logging.getLogger(f"Chunker.{name}")
    
    @abstractmethod
    def chunk(self, content: str, **kwargs) -> List[DocumentChunk]:
        """
        Split document into chunks
        
        Args:
            content: Document content
            **kwargs: Additional parameters
            
        Returns:
            List of DocumentChunk
        """
        pass
    
    def log(self, message: str, level: str = "info"):
        """Unified logging"""
        getattr(self.logger, level)(f"[{self.name}] {message}")