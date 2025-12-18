"""
API Models
Pydantic models for request/response validation
"""

from typing import Optional, Any, Dict, List
from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    """Request model for the /query endpoint."""
    
    query: str = Field(
        ...,
        description="Natural language question",
        min_length=1,
        max_length=2000,
        examples=["Which URLs do not use HTTPS and have title tags longer than 60 characters?"]
    )
    propertyId: Optional[str] = Field(
        None,
        description="GA4 Property ID (required for analytics queries)",
        examples=["123456789"]
    )
    
    class Config:
        json_schema_extra = {
            "examples": [
                {
                    "query": "Which URLs do not use HTTPS and have title tags longer than 60 characters?"
                },
                {
                    "propertyId": "123456789",
                    "query": "Give me daily breakdown of page views for the last 14 days"
                }
            ]
        }


class QueryResponse(BaseModel):
    """Response model for query results."""
    
    status: str = Field(
        ...,
        description="Query status: success, error, or partial"
    )
    answer: Optional[str] = Field(
        None,
        description="Natural language answer"
    )
    data: Optional[Any] = Field(
        None,
        description="Structured data (when JSON output requested)"
    )
    error: Optional[str] = Field(
        None,
        description="Error message if status is error"
    )
    
    class Config:
        json_schema_extra = {
            "examples": [
                {
                    "status": "success",
                    "answer": "Found 15 URLs that do not use HTTPS and have title tags longer than 60 characters.",
                    "data": {"count": 15, "urls": ["http://example.com/page1"]}
                }
            ]
        }


class HealthResponse(BaseModel):
    """Response model for health check."""
    
    status: str = Field(..., description="Service status")
    version: str = Field(..., description="API version")
    agents: Dict[str, bool] = Field(..., description="Agent availability status")


class SheetsResponse(BaseModel):
    """Response model for available sheets."""
    
    sheets: List[str] = Field(..., description="List of available sheet names")


class ColumnsResponse(BaseModel):
    """Response model for sheet columns."""
    
    sheet: str = Field(..., description="Sheet name")
    columns: List[str] = Field(..., description="List of column names")
