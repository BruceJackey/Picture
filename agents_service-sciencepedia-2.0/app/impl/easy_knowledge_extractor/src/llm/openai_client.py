from typing import List, Dict
from openai import AzureOpenAI, OpenAI

from .base_client import BaseLLMClient


class AzureOpenAIClient(BaseLLMClient):
    """OpenAI client implementation - thread-safe version"""
    
    def __init__(
        self, 
        api_key: str, 
        model_name: str = "gpt-4",
        base_url: str = "",
        api_version: str = "2024-12-01-preview",
        max_tokens: int = 4000,
        temperature: float = 0.0
    ):
        super().__init__(model_name)
        
        self.api_key = api_key
        self.base_url = base_url
        self.api_version = api_version
        self.max_tokens = max_tokens
        self.temperature = temperature
        
        self.client = AzureOpenAI(
            api_key=self.api_key,
            api_version=self.api_version,
            azure_endpoint=self.base_url
        )
        
        self.logger.info(f"OpenAI client initialized: model={model_name}")
    
    def chat_completion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """OpenAI API call - thread-safe version"""
        try:
            result = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
            )
            
            # Validate return result
            if not result or not result.choices:
                raise ValueError("OpenAI API returned invalid format: no choices")
            
            content = result.choices[0].message.content
            
            # Update token statistics
            if result.usage:
                self._update_usage(result.usage.to_dict())
            
            # Ensure return string
            if content is None:
                self.logger.warning("API returned None for content")
                return ""
            
            return str(content).strip()
        
        except Exception as e:
            self.logger.error(f"API request failed: {e}")
            raise
    
    async def chat_acompletion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """Async API call (not yet implemented)"""
        raise NotImplementedError("Async call not yet implemented")

class OpenAIClient(BaseLLMClient):
    """OpenAI client implementation - thread-safe version"""
    def __init__(
        self, 
        api_key: str, 
        model_name: str = "gpt-4",
        base_url: str = "",
        api_version: str = "2024-12-01-preview",
        max_tokens: int = 4000,
        temperature: float = 0.0
    ):
        super().__init__(model_name)
        self.api_key = api_key
        self.base_url = base_url
        self.api_version = api_version
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )
        self.logger.info(f"OpenAI client initialized: model={model_name}")
    
    def chat_completion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """OpenAI API call - thread-safe version"""
        try:
            result = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
            )
            # Validate response
            if not result or not result.choices:
                raise ValueError("Invalid OpenAI API response format: no choices")
            
            content = result.choices[0].message.content
            
            # Update token usage statistics
            if result.usage:
                self._update_usage(result.usage.to_dict())
            
            # Ensure return value is a string
            if content is None:
                self.logger.warning("API returned None for content")
                return ""
            
            return str(content).strip()
            
        except Exception as e:
            self.logger.error(f"API request failed: {e}")
            raise
    
    async def chat_acompletion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """Async API call (not yet implemented)"""
        raise NotImplementedError("Async calls not yet implemented")