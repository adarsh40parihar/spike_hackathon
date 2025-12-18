"""
Main Application Entry Point.
FastAPI application setup and configuration.
"""
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router
from config.settings import SERVER_HOST, SERVER_PORT

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

# Create FastAPI application
app = FastAPI(
    title="Spike AI Analytics Backend",
    description="""
    Production-ready AI backend for answering natural-language questions about:
    - Web Analytics (GA4)
    - SEO Audits (Screaming Frog exports)
    
    This system uses agent-based reasoning to process queries and return
    structured data with natural language explanations.
    """,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(router)


@app.on_event("startup")
async def startup_event():
    """Application startup event."""
    logger.info("=" * 60)
    logger.info("Spike AI Analytics Backend Starting...")
    logger.info(f"Server: {SERVER_HOST}:{SERVER_PORT}")
    logger.info("=" * 60)
    
    # Validate credentials file exists
    from config.settings import CREDENTIALS_PATH
    if CREDENTIALS_PATH.exists():
        logger.info(f"✓ Found credentials.json at {CREDENTIALS_PATH}")
    else:
        logger.warning(f"⚠ credentials.json not found at {CREDENTIALS_PATH}")
        logger.warning("  GA4 queries will fail until credentials are provided.")


@app.on_event("shutdown")
async def shutdown_event():
    """Application shutdown event."""
    logger.info("Spike AI Analytics Backend shutting down...")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=SERVER_HOST,
        port=SERVER_PORT,
        reload=False,
        log_level="info"
    )
