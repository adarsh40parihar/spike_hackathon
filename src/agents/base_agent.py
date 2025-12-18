"""
Base Agent - Simplified
"""

from dataclasses import dataclass
from typing import Any, Optional
from enum import Enum


class AgentType(str, Enum):
    SEO = "seo"
    ANALYTICS = "analytics"


@dataclass
class AgentResponse:
    """Response from agents."""
    status: str
    answer: Optional[str] = None
    data: Optional[Any] = None
    error: Optional[str] = None
    agent_type: Optional[str] = None
