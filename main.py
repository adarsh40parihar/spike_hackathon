"""
Spike AI - Main Application
FastAPI server for SEO and Analytics analysis
"""

import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.config import get_settings
from src.loaders.sheets_loader import GoogleSheetsLoader
from src.agents.seo_agent import SEOAgent
from src.agents.analytics_agent import AnalyticsAgent
from src.orchestrator.orchestrator import Orchestrator
from src.api.routes import router, set_orchestrator

settings = get_settings()

# Create FastAPI app
app = FastAPI(
    title="Spike AI Agent",
    description="""
    AI backend for answering natural-language questions about:
    - Web Analytics (GA4) - Tier 1
    - SEO Audits (Screaming Frog exports) - Tier 2
    
    This system uses agent-based reasoning to process queries and return
    structured data with natural language explanations.
    """,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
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
    """Initialize agents on startup."""
    print("=" * 60)
    print("Starting Spike AI Agent")
    print(f"Server: {settings.host}:{settings.port}")
    print("=" * 60)
    
    seo_agent = None
    analytics_agent = None
    
    # Initialize SEO Agent
    try:
        if not settings.google_sheets_api_key:
            raise RuntimeError(
                "GOOGLE_SHEETS_API_KEY is required for SEO agent sheet discovery. "
                "Set it in your environment or .env file."
            )

        loader = GoogleSheetsLoader(api_key=settings.google_sheets_api_key)
        seo_agent = SEOAgent(loader, settings.google_sheets_url)
        print(f"✓ SEO Agent initialized with {len(seo_agent.available_sheets)} sheets")
    except Exception as e:
        print(f"⚠ SEO Agent initialization failed: {e}")
    
    # Initialize Analytics Agent
    try:
        credentials_path = Path(settings.credentials_path)
        if credentials_path.exists():
            analytics_agent = AnalyticsAgent()
            print(f"✓ Analytics Agent initialized (credentials found at {credentials_path})")
        else:
            print(f"⚠ credentials.json not found at {credentials_path}")
            print("  GA4 queries will fail until credentials are provided.")
            # Still create agent - it will return proper error messages
            analytics_agent = AnalyticsAgent()
    except Exception as e:
        print(f"⚠ Analytics Agent initialization failed: {e}")
    
    # Initialize Orchestrator with both agents
    orchestrator = Orchestrator(seo_agent=seo_agent, analytics_agent=analytics_agent)
    set_orchestrator(orchestrator)
    
    print("=" * 60)
    print("Spike AI Ready!")
    print(f"  - SEO Agent: {'✓ Active' if seo_agent else '✗ Inactive'}")
    print(f"  - Analytics Agent: {'✓ Active' if analytics_agent else '✗ Inactive'}")
    print("=" * 60)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
