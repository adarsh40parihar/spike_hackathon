"""
API Routes - Simplified
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Any

router = APIRouter()

# Global orchestrator reference
_orchestrator = None


class QueryRequest(BaseModel):
    query: str
    propertyId: Optional[str] = None


class QueryResponse(BaseModel):
    status: str
    answer: Optional[str] = None
    data: Optional[Any] = None
    error: Optional[str] = None


def set_orchestrator(orchestrator):
    """Set orchestrator instance."""
    global _orchestrator
    _orchestrator = orchestrator


@router.post("/query", response_model=QueryResponse)
async def query_endpoint(request: QueryRequest):
    """Main query endpoint."""
    if not _orchestrator:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    
    result = _orchestrator.process_query(request.query, request.propertyId)
    
    return QueryResponse(
        status=result.status,
        answer=result.answer,
        data=result.data,
        error=result.error
    )


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    agents = _orchestrator.get_available_agents() if _orchestrator else {}
    return {"status": "healthy", "agents": agents}


@router.get("/sheets")
async def list_sheets():
    """List available sheets."""
    if not _orchestrator or not _orchestrator.seo_agent:
        raise HTTPException(status_code=503, detail="SEO Agent not available")
    
    return {"sheets": _orchestrator.seo_agent.available_sheets}
