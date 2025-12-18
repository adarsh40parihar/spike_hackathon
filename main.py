"""
Spike AI - Main Application
Simplified FastAPI server for SEO analysis
"""

import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.config import get_settings
from src.loaders.sheets_loader import GoogleSheetsLoader
from src.agents.seo_agent import SEOAgent
from src.orchestrator.orchestrator import Orchestrator
from src.api.routes import router, set_orchestrator

settings = get_settings()

# Create FastAPI app
app = FastAPI(
    title="Spike AI SEO Agent",
    description="AI backend for SEO analysis queries",
    version="1.0.0"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(router)


@app.on_event("startup")
async def startup():
    """Initialize on startup."""
    print("=" * 50)
    print("Starting Spike AI SEO Agent")
    print("=" * 50)
    
    try:
        # Initialize loader (public mode)
        loader = GoogleSheetsLoader()
        
        # Initialize SEO Agent
        seo_agent = SEOAgent(loader, settings.google_sheets_url)
        print(f"Available sheets: {seo_agent.available_sheets}")
        
        # Initialize Orchestrator
        orchestrator = Orchestrator(seo_agent=seo_agent)
        set_orchestrator(orchestrator)
        
        print("=" * 50)
        print("Spike AI Ready!")
        print("=" * 50)
        
    except Exception as e:
        print(f"Error during startup: {e}")
        # Create minimal orchestrator
        set_orchestrator(Orchestrator())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
