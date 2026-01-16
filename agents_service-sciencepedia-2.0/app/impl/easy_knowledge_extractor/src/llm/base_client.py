from abc import ABC, abstractmethod
from typing import List, Dict
import logging
import threading

from ..utils.data_structure import TokenUsage


class BaseLLMClient(ABC):
    """LLM client abstract base class"""
    
    def __init__(self, model_name: str = "gpt-4"):
        self.model_name = model_name
        self.logger = logging.getLogger(self.__class__.__name__)
        self._usage = TokenUsage()
        self._lock = threading.Lock()
    
    @abstractmethod
    def chat_completion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """Synchronous chat completion request"""
        raise NotImplementedError("Subclasses must implement this method")
    
    @abstractmethod
    async def chat_acompletion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """Asynchronous chat completion request"""
        raise NotImplementedError("Subclasses must implement this method")
    
    @property
    def total_tokens(self) -> int:
        """Get total token count"""
        with self._lock:
            return self._usage.total_tokens
    
    @property
    def completion_tokens(self) -> int:
        """Get completion token count"""
        with self._lock:
            return self._usage.completion_tokens
    
    @property
    def prompt_tokens(self) -> int:
        """Get prompt token count"""
        with self._lock:
            return self._usage.prompt_tokens
    
    def get_usage_stats(self) -> dict:
        """Get usage statistics"""
        with self._lock:
            return self._usage.to_dict()
    
    def _update_usage(self, usage_dict: dict):
        """Thread-safe update of token statistics"""
        with self._lock:
            self._usage.add(usage_dict)