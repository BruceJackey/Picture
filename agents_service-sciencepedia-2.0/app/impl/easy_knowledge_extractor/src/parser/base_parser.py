from abc import ABC, abstractmethod
from typing import Any
import logging


class BaseParser(ABC):
    """Base class for document parsers"""
    
    def __init__(self, name: str = "BaseParser"):
        self.name = name
        self.logger = logging.getLogger(f"Parser.{name}")
    
    @abstractmethod
    def parse(self, file_path: str, **kwargs) -> str:
        """
        Parse document
        
        Args:
            file_path: File path
            **kwargs: Additional parameters
            
        Returns:
            Parsed text content
        """
        pass
    
    def log(self, message: str, level: str = "info"):
        """Unified logging method"""
        getattr(self.logger, level)(f"[{self.name}] {message}")