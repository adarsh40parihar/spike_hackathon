"""
API Request/Response Models.
Defines Pydantic models for API validation.
"""
from typing import Optional, Any, Dict, List
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """
    API request model for the /query endpoint.
    
    Attributes:
        query: Natural language question
        propertyId: GA4 property ID (required for analytics queries)
    """
    query: str = Field(
        ...,
        description="Natural language question about analytics or SEO",
        min_length=1,
        max_length=5000
    )
    propertyId: Optional[str] = Field(
        None,
        description="GA4 property ID (required for analytics queries)"
    )


class QueryResponse(BaseModel):
    """
    API response model for the /query endpoint.
    
    Attributes:
        success: Whether the query was successful
        data: Structured data from the agent(s)
        explanation: Natural language explanation of results
        error: Error message if unsuccessful
        agent: Name of the agent(s) that handled the query
    """
    success: bool = Field(..., description="Whether the query was successful")
    data: Optional[Any] = Field(None, description="Structured data from the query")
    explanation: str = Field("", description="Natural language explanation of results")
    error: Optional[str] = Field(None, description="Error message if unsuccessful")
    agent: Optional[str] = Field(None, description="Agent that handled the query")
    


class HealthResponse(BaseModel):
    """Health check response model."""
    status: str = Field(..., description="Service status")
    version: str = Field(..., description="API version")
    agents: List[str] = Field(..., description="Available agents")
