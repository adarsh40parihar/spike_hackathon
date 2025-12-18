"""
Base Agent Interface.
Defines the contract that all agents must implement.
"""
from abc import ABC, abstractmethod
from typing import Dict, Any
from dataclasses import dataclass


@dataclass
class AgentResponse:
    """Standardized response from an agent."""
    success: bool
    data: Any
    explanation: str
    error: str = None
    agent_name: str = ""
    raw_query: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        result = {
            "success": self.success,
            "explanation": self.explanation,
            "data": self.data,
            "agent": self.agent_name,
        }
        if self.error:
            result["error"] = self.error
        return result


class BaseAgent(ABC):
    """
    Abstract base class for all agents.
    Agents are responsible for handling specific domains (GA4, SEO, etc.)
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Return the agent's name."""
        pass
    
    @property
    @abstractmethod
    def description(self) -> str:
        """Return a description of what this agent handles."""
        pass
    
    @abstractmethod
    def can_handle(self, query: str, context: Dict[str, Any]) -> bool:
        """
        Determine if this agent can handle the given query.
        
        Args:
            query: Natural language query
            context: Additional context (e.g., propertyId for GA4)
            
        Returns:
            bool: True if this agent can handle the query
        """
        pass
    
    @abstractmethod
    async def execute(self, query: str, context: Dict[str, Any]) -> AgentResponse:
        """
        Execute the query and return results.
        
        Args:
            query: Natural language query
            context: Additional context (e.g., propertyId for GA4)
            
        Returns:
            AgentResponse: The agent's response
        """
        pass
