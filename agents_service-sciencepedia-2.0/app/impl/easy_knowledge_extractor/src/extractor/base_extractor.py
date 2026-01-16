from abc import ABC, abstractmethod
from typing import List, Any
import logging

from ..utils.data_structure import DocumentChunk


class BaseExtractor(ABC):
    """Knowledge extractor base class"""
    
    def __init__(self, name: str = "BaseExtractor"):
        self.name = name
        self.logger = logging.getLogger(f"Extractor.{name}")
    
    @abstractmethod
    def extract(self, chunks: List[DocumentChunk], **kwargs) -> Any:
        """
        Extract knowledge from chunks
        
        Args:
            chunks: Document chunk list
            **kwargs: Additional parameters
            
        Returns:
            Extraction result
        """
        pass
    
    def log(self, message: str, level: str = "info"):
        """Unified logging"""
        getattr(self.logger, level)(f"[{self.name}] {message}")