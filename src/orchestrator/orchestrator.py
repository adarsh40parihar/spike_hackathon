"""
Orchestrator - Simplified
Routes queries to appropriate agents
"""

from typing import Optional
from src.agents.base_agent import AgentResponse
from src.agents.seo_agent import SEOAgent


class Orchestrator:
    """Routes queries to SEO or Analytics agent."""
    
    SEO_KEYWORDS = [
        'seo', 'title', 'meta', 'description', 'indexab', 'crawl', 
        'sitemap', 'robots', 'canonical', 'duplicate', 'https', 'ssl',
        'status', '404', '500', 'redirect', 'h1', 'url', 'page'
    ]
    
    def __init__(self, seo_agent: Optional[SEOAgent] = None, analytics_agent=None):
        self.seo_agent = seo_agent
        self.analytics_agent = analytics_agent
    
    def process_query(self, query: str, property_id: Optional[str] = None) -> AgentResponse:
        """Process a query and route to appropriate agent."""
        
        # Check if SEO query
        query_lower = query.lower()
        is_seo = any(kw in query_lower for kw in self.SEO_KEYWORDS)
        
        if is_seo and self.seo_agent:
            return self.seo_agent.analyze(query)
        
        # Default to SEO agent if available
        if self.seo_agent:
            return self.seo_agent.analyze(query)
        
        return AgentResponse(
            status="error",
            error="No agent available to handle this query"
        )
    
    def get_available_agents(self) -> dict:
        """Return available agents."""
        return {
            "seo": self.seo_agent is not None,
            "analytics": self.analytics_agent is not None
        }
