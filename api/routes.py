"""
API Routes.
Defines the HTTP endpoints for the application.
"""
import logging
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from api.models import QueryRequest, QueryResponse, HealthResponse
from orchestrator import orchestrator

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Health check endpoint.
    Returns service status and available agents.
    """
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        agents=[agent.name for agent in orchestrator.agents]
    )


@router.post("/query", response_model=QueryResponse)
async def process_query(request: QueryRequest):
    """
    Process a natural language query.
    
    This is the main endpoint for the application.
    It accepts natural language questions about:
    - Web Analytics (GA4) - requires propertyId
    - SEO Audits (Screaming Frog exports)
    
    The orchestrator routes the query to the appropriate agent(s)
    and returns a unified response.
    """
    logger.info(f"Received query: {request.query}")
    logger.info(f"PropertyId: {request.propertyId}")
    
    try:
        # Build context for the orchestrator
        context = {}
        if request.propertyId:
            context["propertyId"] = request.propertyId
        
        # Process the query through the orchestrator
        result = await orchestrator.process(request.query, context)
        
        # Build response
        response = QueryResponse(
            success=result.success,
            data=result.data,
            explanation=result.explanation,
            error=result.error,
            agent=result.agent_name
        )
        
        return response
        
    except Exception as e:
        logger.error(f"Error processing query: {e}", exc_info=True)
        return QueryResponse(
            success=False,
            data=None,
            explanation="",
            error=f"Internal server error: {str(e)}",
            agent=None
        )
