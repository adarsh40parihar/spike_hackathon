"""
Application Settings and Configuration
Centralized configuration management using Pydantic
"""

from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field
import os


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    Supports .env file for local development.
    """
    
    # Application
    app_name: str = Field(default="Spike AI Agent", description="Application name")
    app_version: str = Field(default="1.0.0", description="Application version")
    debug: bool = Field(default=False, description="Debug mode")
    
    # Server
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=8080, description="Server port")
    
    # Google Credentials
    credentials_path: str = Field(
        default="credentials.json",
        description="Path to Google service account credentials"
    )
    
    # Google Sheets SEO Data
    google_sheets_url: str = Field(
        default="https://docs.google.com/spreadsheets/d/1zzf4ax_H2WiTBVrJigGjF2Q3Yz-qy2qMCbAMKvl6VEE/edit",
        description="URL of SEO data Google Sheet"
    )

    google_sheets_api_key: Optional[str] = Field(
        default=None,
        description="Google Sheets API key (required to discover real sheet names)"
    )
    
    # LiteLLM Configuration
    litellm_base_url: str = Field(
        default="http://3.110.18.218",
        description="LiteLLM proxy base URL"
    )
    litellm_api_key: Optional[str] = Field(
        default=None,
        description="LiteLLM API key"
    )
    llm_model: str = Field(
        default="gemini-2.5-flash",
        description="Default LLM model to use"
    )
    
    # Timeouts and Limits
    llm_timeout: int = Field(default=60, description="LLM request timeout in seconds")
    max_retries: int = Field(default=5, description="Maximum retry attempts for LLM calls")
    cache_ttl: int = Field(default=300, description="Cache TTL in seconds")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.
    Uses lru_cache for singleton pattern.
    """
    return Settings()
