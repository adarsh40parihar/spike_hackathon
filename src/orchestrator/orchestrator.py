"""
Orchestrator - Routes queries to appropriate agents
Supports both SEO Agent (Tier 2) and Analytics Agent (Tier 1)
"""

from typing import Optional
from src.agents.base_agent import AgentResponse
from src.agents.seo_agent import SEOAgent
from src.agents.analytics_agent import AnalyticsAgent


class Orchestrator:
    """Routes queries to SEO or Analytics agent based on context."""
    
    # SEO-related keywords
    SEO_KEYWORDS = [
        'seo', 'title', 'meta', 'description', 'indexab', 'crawl', 
        'sitemap', 'robots', 'canonical', 'duplicate', 'https', 'ssl',
        'status', '404', '500', 'redirect', 'h1', 'screaming frog',
        'audit', 'heading', 'tag'
    ]
    
    # Analytics-related keywords  
    ANALYTICS_KEYWORDS = [
        'page view', 'pageview', 'views', 'traffic',
        'users', 'visitors', 'sessions', 'bounce',
        'engagement', 'conversion', 'revenue',
        'source', 'medium', 'channel', 'campaign',
        'device', 'browser', 'country', 'city',
        'landing page', 'exit page', 'average',
        'daily', 'weekly', 'monthly', 'trend',
        'analytics', 'metrics', 'ga4', 'google analytics'
    ]
    
    def __init__(self, seo_agent: Optional[SEOAgent] = None, analytics_agent: Optional[AnalyticsAgent] = None):
        self.seo_agent = seo_agent
        self.analytics_agent = analytics_agent
        print(f"Orchestrator initialized - SEO: {seo_agent is not None}, Analytics: {analytics_agent is not None}")
    
    def _detect_intent(self, query: str, property_id: Optional[str] = None) -> str:
        """
        Detect the primary intent of the query.
        
        Returns:
            'analytics', 'seo', or 'unknown'
        """
        query_lower = query.lower()
        
        has_analytics = any(kw in query_lower for kw in self.ANALYTICS_KEYWORDS)
        has_seo = any(kw in query_lower for kw in self.SEO_KEYWORDS)
        
        # If propertyId is provided and analytics keywords found, prefer analytics
        if property_id and has_analytics:
            return "analytics"
        
        # If SEO keywords and no propertyId, prefer SEO
        if has_seo and not property_id:
            return "seo"
        
        # If both, prefer analytics if propertyId provided
        if has_analytics and has_seo:
            return "analytics" if property_id else "seo"
        
        # Single intent
        if has_analytics:
            return "analytics"
        if has_seo:
            return "seo"
        
        # Default based on available context
        if property_id:
            return "analytics"
        
        return "seo"  # Default to SEO if no clear intent
    
    def process_query(self, query: str, property_id: Optional[str] = None) -> AgentResponse:
        """
        Process a query and route to appropriate agent.
        
        Args:
            query: Natural language question
            property_id: Optional GA4 property ID for analytics queries
            
        Returns:
            AgentResponse from the appropriate agent
        """
        # Detect intent
        intent = self._detect_intent(query, property_id)
        print(f"Detected intent: {intent}")
        
        # Route to Analytics Agent
        if intent == "analytics":
            if property_id and self.analytics_agent:
                print(f"Routing to Analytics Agent (propertyId: {property_id})")
                response = self.analytics_agent.analyze(query, property_id)
                response.agent_type = "analytics"
                return response
            elif not property_id:
                return AgentResponse(
                    status="error",
                    error="propertyId is required for analytics queries",
                    answer="This appears to be an analytics query but no propertyId was provided. Please include a valid GA4 propertyId in your request.",
                    agent_type="orchestrator"
                )
            else:
                return AgentResponse(
                    status="error",
                    error="Analytics Agent not available",
                    answer="The Analytics Agent is not configured.",
                    agent_type="orchestrator"
                )
        
        # Route to SEO Agent
        if intent == "seo" and self.seo_agent:
            print("Routing to SEO Agent")
            response = self.seo_agent.analyze(query)
            response.agent_type = "seo"
            return response
        
        # Fallback - try SEO agent if available
        if self.seo_agent:
            print("Fallback: routing to SEO Agent")
            response = self.seo_agent.analyze(query)
            response.agent_type = "seo"
            return response
        
        return AgentResponse(
            status="error",
            error="No agent available to handle this query",
            answer="No suitable agent found for your query. Please ensure the required agents are configured.",
            agent_type="orchestrator"
        )
    
    def get_available_agents(self) -> dict:
        """Return available agents status."""
        return {
            "seo": self.seo_agent is not None,
            "analytics": self.analytics_agent is not None
        }
