"""
API Routes - Handles both SEO and Analytics queries
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Any, List

router = APIRouter()

# Global orchestrator reference
_orchestrator = None


class QueryRequest(BaseModel):
    """Request model for the /query endpoint."""
    query: str
    propertyId: Optional[str] = None


class QueryResponse(BaseModel):
    """Response model for query results."""
    status: str
    answer: Optional[str] = None
    data: Optional[Any] = None
    error: Optional[str] = None
    agent: Optional[str] = None


class HealthResponse(BaseModel):
    """Health check response model."""
    status: str
    version: str
    agents: dict


def set_orchestrator(orchestrator):
    """Set orchestrator instance."""
    global _orchestrator
    _orchestrator = orchestrator


@router.post("/query", response_model=QueryResponse)
async def query_endpoint(request: QueryRequest):
    """
    Main query endpoint.
    
    Process a natural language query and route to appropriate agent:
    - Analytics queries (with propertyId) → Analytics Agent (GA4)
    - SEO queries → SEO Agent (Screaming Frog data)
    """
    if not _orchestrator:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    
    result = _orchestrator.process_query(request.query, request.propertyId)
    
    return QueryResponse(
        status=result.status,
        answer=result.answer,
        data=result.data,
        error=result.error,
        agent=result.agent_type
    )


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Health check endpoint.
    Returns service status and available agents.
    """
    agents = _orchestrator.get_available_agents() if _orchestrator else {}
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        agents=agents
    )


@router.get("/sheets")
async def list_sheets():
    """List available SEO data sheets."""
    if not _orchestrator or not _orchestrator.seo_agent:
        raise HTTPException(status_code=503, detail="SEO Agent not available")
    
    return {"sheets": _orchestrator.seo_agent.available_sheets}


@router.get("/agents")
async def list_agents():
    """List available agents and their capabilities."""
    if not _orchestrator:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    agents_info = {
        "available_agents": _orchestrator.get_available_agents(),
        "agents": []
    }
    
    if _orchestrator.seo_agent:
        agents_info["agents"].append({
            "name": "SEO Agent",
            "type": "seo",
            "description": "Analyzes Screaming Frog SEO crawl data",
            "requires": "Google Sheets URL with SEO data",
            "sheets": _orchestrator.seo_agent.available_sheets
        })
    
    if _orchestrator.analytics_agent:
        agents_info["agents"].append({
            "name": "Analytics Agent",
            "type": "analytics",
            "description": "Analyzes Google Analytics 4 data",
            "requires": "GA4 propertyId in request",
            "capabilities": [
                "Page views and user metrics",
                "Traffic source analysis",
                "Device and geography breakdown",
                "Date range comparisons",
                "Custom dimension filters"
            ]
        })
    
    return agents_info
