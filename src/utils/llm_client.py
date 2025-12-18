"""
LLM Client - Uses LiteLLM proxy for AI capabilities
"""

import time
import json
from typing import Optional, Dict, Any, List
from openai import OpenAI
from src.config import get_settings

settings = get_settings()


class LLMClient:
    """Client for LLM interactions via LiteLLM proxy."""
    
    def __init__(self):
        self.client = OpenAI(
            api_key=settings.litellm_api_key or "sk-dummy",
            base_url=settings.litellm_base_url
        )
        self.model = settings.llm_model
        self.max_retries = settings.max_retries
        self.timeout = settings.llm_timeout
        print(f"LLM Client initialized with model: {self.model}")
    
    def call(self, messages: List[Dict[str, str]], temperature: float = 0.3) -> Optional[str]:
        """Make LLM call with exponential backoff retry."""
        base_delay = 1
        
        for attempt in range(self.max_retries):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,  # type: ignore
                    temperature=temperature,
                    timeout=self.timeout
                )
                return response.choices[0].message.content
            except Exception as e:
                error_code = getattr(e, 'status_code', None)
                if error_code == 429:
                    wait_time = base_delay * (2 ** attempt)
                    print(f"Rate limited. Retrying in {wait_time}s (attempt {attempt + 1}/{self.max_retries})")
                    time.sleep(wait_time)
                else:
                    print(f"LLM Error: {e}")
                    if attempt == self.max_retries - 1:
                        raise
                    time.sleep(base_delay)
        
        return None


# Singleton
_llm_client: Optional[LLMClient] = None

def get_llm_client() -> LLMClient:
    """Get or create LLM client singleton."""
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client
