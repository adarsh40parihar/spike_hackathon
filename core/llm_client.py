"""
LLM Client for interacting with LiteLLM proxy.
Uses OpenAI-compatible API with exponential backoff for rate limiting.
"""
import time
import json
import logging
from typing import Optional, Dict, Any

from openai import OpenAI, APIError, APIConnectionError, RateLimitError

from config.settings import (
    LITELLM_BASE_URL,
    LITELLM_API_KEY,
    LITELLM_MODEL,
    MAX_RETRIES,
    BASE_RETRY_DELAY
)

logger = logging.getLogger(__name__)


class LLMClient:
    """
    Client for LiteLLM proxy API.
    Implements exponential backoff for handling rate limits.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None
    ):
        """
        Initialize the LLM client.
        
        Args:
            api_key: LiteLLM API key (defaults to env var)
            base_url: LiteLLM base URL (defaults to env var)
            model: Model to use (defaults to env var)
        """
        self.api_key = api_key or LITELLM_API_KEY
        self.base_url = base_url or LITELLM_BASE_URL
        self.model = model or LITELLM_MODEL
        
        if not self.api_key:
            raise ValueError(
                "LiteLLM API key not provided. Set LITELLM_API_KEY environment variable."
            )
        
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )
    
    def _exponential_backoff(self, attempt: int) -> float:
        """Calculate backoff time for retry."""
        return BASE_RETRY_DELAY * (2 ** attempt)
    
    def chat_completion(
        self,
        messages: list,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        response_format: Optional[Dict[str, str]] = None
    ) -> str:
        """
        Send a chat completion request with retry logic.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Sampling temperature (0-1)
            max_tokens: Maximum tokens in response
            response_format: Optional response format (e.g., {"type": "json_object"})
            
        Returns:
            str: The assistant's response content
            
        Raises:
            Exception: If all retries fail
        """
        last_error = None
        
        for attempt in range(MAX_RETRIES):
            try:
                kwargs = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                
                if response_format:
                    kwargs["response_format"] = response_format
                
                response = self.client.chat.completions.create(**kwargs)
                return response.choices[0].message.content
                
            except RateLimitError as e:
                wait_time = self._exponential_backoff(attempt)
                logger.warning(
                    f"Rate limited (429). Retrying in {wait_time}s (attempt {attempt + 1}/{MAX_RETRIES})"
                )
                last_error = e
                time.sleep(wait_time)
                
            except APIConnectionError as e:
                wait_time = self._exponential_backoff(attempt)
                logger.warning(
                    f"Connection error. Retrying in {wait_time}s (attempt {attempt + 1}/{MAX_RETRIES})"
                )
                last_error = e
                time.sleep(wait_time)
                
            except APIError as e:
                if hasattr(e, 'status_code') and e.status_code == 429:
                    wait_time = self._exponential_backoff(attempt)
                    logger.warning(
                        f"Rate limited. Retrying in {wait_time}s (attempt {attempt + 1}/{MAX_RETRIES})"
                    )
                    last_error = e
                    time.sleep(wait_time)
                else:
                    raise e
        
        raise Exception(f"Failed after {MAX_RETRIES} retries. Last error: {last_error}")
    
    def parse_json_response(self, response: str) -> Dict[str, Any]:
        """
        Parse JSON from LLM response, handling markdown code blocks.
        
        Args:
            response: Raw LLM response string
            
        Returns:
            dict: Parsed JSON object
        """
        # Clean up the response - remove markdown code blocks if present
        cleaned = response.strip()
        
        # Remove markdown json code blocks
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:]
        
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        
        cleaned = cleaned.strip()
        
        return json.loads(cleaned)


# Global instance
llm_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """Get or create the global LLM client instance."""
    global llm_client
    if llm_client is None:
        llm_client = LLMClient()
    return llm_client
