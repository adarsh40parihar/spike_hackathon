"""
Orchestrator - Central decision-making layer.
Handles intent detection, agent routing, and response aggregation.
"""
import logging
from typing import Dict, Any, List, Optional

from agents.base_agent import BaseAgent, AgentResponse
from agents.analytics_agent import AnalyticsAgent
from core.llm_client import get_llm_client

logger = logging.getLogger(__name__)


class Orchestrator:
    """
    Central orchestrator for routing queries to appropriate agents.
    
    Responsibilities:
    - Intent detection
    - Agent selection and routing
    - Task decomposition (for complex queries)
    - Response aggregation
    """
    
    def __init__(self):
        """Initialize the orchestrator with available agents."""
        self.agents: List[BaseAgent] = []
        self._register_agents()
    
    def _register_agents(self):
        """Register all available agents."""
        # Register Analytics Agent (Tier 1)
        self.agents.append(AnalyticsAgent())
        
        # Future: Register SEO Agent (Tier 2)
        # self.agents.append(SEOAgent())
        
        logger.info(f"Registered {len(self.agents)} agents: {[a.name for a in self.agents]}")
    
    def _detect_intent(self, query: str, context: Dict[str, Any]) -> str:
        """
        Detect the primary intent of the query.
        
        Args:
            query: Natural language query
            context: Request context
            
        Returns:
            Intent string ('analytics', 'seo', 'multi', 'unknown')
        """
        query_lower = query.lower()
        
        # Check for analytics-related terms
        analytics_signals = [
            "page view", "pageview", "views", "traffic", "users",
            "visitors", "sessions", "bounce", "engagement",
            "conversion", "revenue", "source", "medium",
            "channel", "campaign", "device", "browser",
            "analytics", "ga4", "google analytics", "daily",
            "weekly", "monthly", "trend", "average"
        ]
        
        # Check for SEO-related terms
        seo_signals = [
            "seo", "title tag", "meta description", "indexability",
            "crawl", "https", "ssl", "canonical", "robots",
            "sitemap", "heading", "h1", "screaming frog",
            "url", "301", "404", "redirect"
        ]
        
        has_analytics = any(term in query_lower for term in analytics_signals)
        has_seo = any(term in query_lower for term in seo_signals)
        has_property_id = bool(context.get("propertyId"))
        
        # Determine intent
        if has_analytics and has_seo:
            return "multi"
        elif has_analytics or has_property_id:
            return "analytics"
        elif has_seo:
            return "seo"
        else:
            # Default to analytics if propertyId is provided
            if has_property_id:
                return "analytics"
            return "unknown"
    
    def _select_agents(
        self, 
        query: str, 
        context: Dict[str, Any],
        intent: str
    ) -> List[BaseAgent]:
        """
        Select appropriate agents based on query and intent.
        
        Args:
            query: Natural language query
            context: Request context
            intent: Detected intent
            
        Returns:
            List of agents to handle the query
        """
        selected = []
        
        for agent in self.agents:
            if agent.can_handle(query, context):
                selected.append(agent)
        
        if not selected:
            logger.warning(f"No agents selected for query: {query}")
        
        return selected
    
    def _aggregate_responses(
        self,
        responses: List[AgentResponse],
        query: str
    ) -> AgentResponse:
        """
        Aggregate responses from multiple agents.
        
        Args:
            responses: List of agent responses
            query: Original query
            
        Returns:
            Aggregated AgentResponse
        """
        if not responses:
            return AgentResponse(
                success=False,
                data=None,
                explanation="No agents were able to handle this query.",
                error="No suitable agent found",
                agent_name="Orchestrator",
                raw_query=query
            )
        
        if len(responses) == 1:
            return responses[0]
        
        # Multiple responses - aggregate them
        # For now, just combine the data and explanations
        combined_data = {}
        combined_explanations = []
        all_success = True
        errors = []
        
        for resp in responses:
            if resp.success:
                combined_data[resp.agent_name] = resp.data
                combined_explanations.append(f"**{resp.agent_name}:**\n{resp.explanation}")
            else:
                all_success = False
                if resp.error:
                    errors.append(f"{resp.agent_name}: {resp.error}")
        
        return AgentResponse(
            success=all_success or bool(combined_data),
            data=combined_data,
            explanation="\n\n".join(combined_explanations),
            error="; ".join(errors) if errors else None,
            agent_name="Orchestrator (Multi-Agent)",
            raw_query=query
        )
    
    async def process(self, query: str, context: Dict[str, Any]) -> AgentResponse:
        """
        Process a natural language query.
        
        Args:
            query: Natural language query
            context: Request context (e.g., propertyId)
            
        Returns:
            AgentResponse with results
        """
        logger.info(f"Processing query: {query}")
        logger.info(f"Context: {context}")
        
        # Step 1: Detect intent
        intent = self._detect_intent(query, context)
        logger.info(f"Detected intent: {intent}")
        
        # Step 2: Select agents
        selected_agents = self._select_agents(query, context, intent)
        
        if not selected_agents:
            # Try to provide helpful error message
            if not context.get("propertyId") and intent in ("analytics", "unknown"):
                return AgentResponse(
                    success=False,
                    data=None,
                    explanation="",
                    error="This appears to be an analytics query but no propertyId was provided. Please include a valid GA4 propertyId in your request.",
                    agent_name="Orchestrator",
                    raw_query=query
                )
            
            return AgentResponse(
                success=False,
                data=None,
                explanation="",
                error="Unable to determine how to handle this query. Please ensure your question is related to web analytics (GA4) or SEO.",
                agent_name="Orchestrator",
                raw_query=query
            )
        
        logger.info(f"Selected agents: {[a.name for a in selected_agents]}")
        
        # Step 3: Execute with selected agents
        responses = []
        for agent in selected_agents:
            try:
                response = await agent.execute(query, context)
                responses.append(response)
            except Exception as e:
                logger.error(f"Agent {agent.name} failed: {e}", exc_info=True)
                responses.append(AgentResponse(
                    success=False,
                    data=None,
                    explanation="",
                    error=f"Agent execution failed: {str(e)}",
                    agent_name=agent.name,
                    raw_query=query
                ))
        
        # Step 4: Aggregate responses
        result = self._aggregate_responses(responses, query)
        
        return result


# Global orchestrator instance
orchestrator = Orchestrator()
