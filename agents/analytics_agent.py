"""
Analytics Agent for GA4.
Handles natural language queries about web analytics using the GA4 Data API.
"""
import logging
from typing import Dict, Any, List, Optional

from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    RunReportRequest,
    Dimension,
    Metric,
    DateRange,
    FilterExpression,
    Filter,
    OrderBy as GA4OrderBy,
    RunReportResponse
)

from agents.base_agent import BaseAgent, AgentResponse
from core.ga4_credentials import ga4_credentials
from core.ga4_parser import ga4_parser, GA4ReportingPlan, DimensionFilter
from core.llm_client import get_llm_client

logger = logging.getLogger(__name__)


class AnalyticsAgent(BaseAgent):
    """
    GA4 Analytics Agent.
    
    Responsibilities:
    - Parse natural language queries into GA4 reporting plans
    - Execute queries against the GA4 Data API
    - Format and explain results
    """
    
    def __init__(self):
        """Initialize the Analytics Agent."""
        self._client: Optional[BetaAnalyticsDataClient] = None
    
    @property
    def name(self) -> str:
        return "Analytics Agent"
    
    @property
    def description(self) -> str:
        return "Handles web analytics queries using Google Analytics 4 Data API"
    
    def _get_client(self) -> BetaAnalyticsDataClient:
        """Get or create the GA4 client."""
        if self._client is None:
            self._client = ga4_credentials.get_client()
        return self._client
    
    def can_handle(self, query: str, context: Dict[str, Any]) -> bool:
        """
        Determine if this agent can handle the query.
        
        For GA4, we need a propertyId in the context.
        We also look for analytics-related keywords.
        """
        # Must have propertyId for GA4 queries
        if "propertyId" not in context or not context["propertyId"]:
            return False
        
        # Keywords that suggest analytics queries
        analytics_keywords = [
            "page view", "pageview", "views", "traffic",
            "users", "visitors", "sessions", "bounce",
            "engagement", "conversion", "revenue",
            "source", "medium", "channel", "campaign",
            "device", "browser", "country", "city",
            "landing page", "exit page", "average",
            "daily", "weekly", "monthly", "trend",
            "analytics", "metrics", "ga4", "google analytics"
        ]
        
        query_lower = query.lower()
        return any(kw in query_lower for kw in analytics_keywords)
    
    def _build_dimension_filter(
        self, 
        filters: List[DimensionFilter]
    ) -> Optional[FilterExpression]:
        """
        Build GA4 filter expression from parsed filters.
        
        Args:
            filters: List of DimensionFilter objects
            
        Returns:
            FilterExpression or None
        """
        if not filters:
            return None
        
        filter_expressions = []
        
        for f in filters:
            string_filter = None
            
            if f.filter_type == "exact":
                string_filter = Filter.StringFilter(
                    value=f.value,
                    match_type=Filter.StringFilter.MatchType.EXACT,
                    case_sensitive=f.case_sensitive
                )
            elif f.filter_type == "contains":
                string_filter = Filter.StringFilter(
                    value=f.value,
                    match_type=Filter.StringFilter.MatchType.CONTAINS,
                    case_sensitive=f.case_sensitive
                )
            elif f.filter_type == "begins_with":
                string_filter = Filter.StringFilter(
                    value=f.value,
                    match_type=Filter.StringFilter.MatchType.BEGINS_WITH,
                    case_sensitive=f.case_sensitive
                )
            elif f.filter_type == "ends_with":
                string_filter = Filter.StringFilter(
                    value=f.value,
                    match_type=Filter.StringFilter.MatchType.ENDS_WITH,
                    case_sensitive=f.case_sensitive
                )
            elif f.filter_type == "regex":
                string_filter = Filter.StringFilter(
                    value=f.value,
                    match_type=Filter.StringFilter.MatchType.PARTIAL_REGEXP,
                    case_sensitive=f.case_sensitive
                )
            
            if string_filter:
                filter_expressions.append(
                    FilterExpression(
                        filter=Filter(
                            field_name=f.dimension,
                            string_filter=string_filter
                        )
                    )
                )
        
        if not filter_expressions:
            return None
        
        if len(filter_expressions) == 1:
            return filter_expressions[0]
        
        # Combine with AND
        return FilterExpression(
            and_group=FilterExpression.AndGroup(expressions=filter_expressions)
        )
    
    def _build_order_by(
        self, 
        plan: GA4ReportingPlan
    ) -> List[GA4OrderBy]:
        """
        Build GA4 order by specification.
        
        Args:
            plan: The reporting plan
            
        Returns:
            List of GA4OrderBy objects
        """
        if not plan.order_by:
            return []
        
        orders = []
        for o in plan.order_by:
            if o.field_type == "metric":
                orders.append(
                    GA4OrderBy(
                        metric=GA4OrderBy.MetricOrderBy(metric_name=o.field),
                        desc=o.descending
                    )
                )
            else:
                orders.append(
                    GA4OrderBy(
                        dimension=GA4OrderBy.DimensionOrderBy(
                            dimension_name=o.field,
                            order_type=GA4OrderBy.DimensionOrderBy.OrderType.ALPHANUMERIC
                        ),
                        desc=o.descending
                    )
                )
        
        return orders
    
    def _execute_ga4_query(
        self, 
        property_id: str, 
        plan: GA4ReportingPlan
    ) -> RunReportResponse:
        """
        Execute a GA4 Data API query.
        
        Args:
            property_id: GA4 property ID
            plan: The reporting plan
            
        Returns:
            RunReportResponse from GA4 API
        """
        client = self._get_client()
        
        # Build request
        request = RunReportRequest(
            property=f"properties/{property_id}",
            dimensions=[Dimension(name=d) for d in plan.dimensions],
            metrics=[Metric(name=m) for m in plan.metrics],
            date_ranges=[
                DateRange(
                    start_date=plan.date_range.start_date,
                    end_date=plan.date_range.end_date
                )
            ],
            limit=plan.limit
        )
        
        # Add filters if present
        if plan.dimension_filters:
            filter_expr = self._build_dimension_filter(plan.dimension_filters)
            if filter_expr:
                request.dimension_filter = filter_expr
        
        # Add ordering if present
        if plan.order_by:
            request.order_bys = self._build_order_by(plan)
        
        logger.info(f"Executing GA4 query for property {property_id}")
        response = client.run_report(request)
        
        return response
    
    def _format_response_data(
        self, 
        response: RunReportResponse,
        plan: GA4ReportingPlan
    ) -> List[Dict[str, Any]]:
        """
        Format GA4 response into structured data.
        
        Args:
            response: GA4 API response
            plan: The reporting plan used
            
        Returns:
            List of data rows as dictionaries
        """
        rows = []
        
        for row in response.rows:
            data_row = {}
            
            # Add dimension values
            for i, dim_value in enumerate(row.dimension_values):
                dim_name = plan.dimensions[i] if i < len(plan.dimensions) else f"dimension_{i}"
                data_row[dim_name] = dim_value.value
            
            # Add metric values
            for i, metric_value in enumerate(row.metric_values):
                metric_name = plan.metrics[i] if i < len(plan.metrics) else f"metric_{i}"
                # Try to parse as number
                try:
                    if '.' in metric_value.value:
                        data_row[metric_name] = float(metric_value.value)
                    else:
                        data_row[metric_name] = int(metric_value.value)
                except ValueError:
                    data_row[metric_name] = metric_value.value
            
            rows.append(data_row)
        
        return rows
    
    def _generate_explanation(
        self,
        query: str,
        plan: GA4ReportingPlan,
        data: List[Dict[str, Any]],
        row_count: int
    ) -> str:
        """
        Generate a SHORT natural language explanation of the results.
        
        Args:
            query: Original user query
            plan: The reporting plan
            data: Formatted response data
            row_count: Total number of rows
            
        Returns:
            Short, natural language explanation (2-4 sentences)
        """
        # Handle empty data - simple, direct message
        if not data or row_count == 0:
            return "No data available for this query. This may indicate no traffic during the specified period or that the page path does not match any recorded data."
        
        try:
            llm = get_llm_client()
            
            # Prepare summary data (limit rows for LLM context)
            summary_data = data[:20] if len(data) > 20 else data
            
            prompt = f"""Answer this analytics question in 2-4 SHORT sentences using natural, conversational language.

Question: {query}
Metrics: {plan.metrics}
Dimensions: {plan.dimensions}
Date Range: {plan.date_range.start_date} to {plan.date_range.end_date}
Data: {summary_data}

STRICT RULES:
- Write 2-4 sentences maximum
- Use natural language (avoid technical symbols like / or `)
- Answer the question directly with numbers from the data
- Be conversational and clear
- NO bullet points, NO technical jargon, NO troubleshooting steps
- If comparing periods, state if traffic is increasing or decreasing"""

            messages = [
                {"role": "system", "content": "You are a concise analytics assistant. Answer in 2-4 SHORT sentences using natural, conversational language. No technical symbols, no bullet points, no long explanations."},
                {"role": "user", "content": prompt}
            ]
            
            explanation = llm.chat_completion(messages=messages, temperature=0.1, max_tokens=150)
            return explanation.strip()
            
        except Exception as e:
            logger.error(f"Failed to generate explanation: {e}")
            # Fallback to basic natural language explanation
            if row_count == 1 and plan.metrics:
                first_row = data[0]
                metric_name = plan.metrics[0]
                if metric_name in first_row:
                    value = first_row[metric_name]
                    return f"Found {value} for the requested metric in the specified time period."
            
            return f"Retrieved {row_count} data points from {plan.date_range.start_date} to {plan.date_range.end_date}."
    
    async def execute(self, query: str, context: Dict[str, Any]) -> AgentResponse:
        """
        Execute a GA4 analytics query.
        
        Args:
            query: Natural language query
            context: Must contain 'propertyId'
            
        Returns:
            AgentResponse with data and explanation
        """
        property_id = context.get("propertyId")
        
        if not property_id:
            return AgentResponse(
                success=False,
                data=None,
                explanation="",
                error="propertyId is required for GA4 queries",
                agent_name=self.name,
                raw_query=query
            )
        
        try:
            # Step 1: Parse the query into a reporting plan
            logger.info(f"Parsing query: {query}")
            plan = ga4_parser.parse(query)
            
            # Step 2: Execute the GA4 query
            logger.info(f"Executing GA4 query with plan: {plan.to_dict()}")
            response = self._execute_ga4_query(property_id, plan)
            
            # Step 3: Format the response data
            data = self._format_response_data(response, plan)
            row_count = len(data)
            
            logger.info(f"Retrieved {row_count} rows from GA4")
            
            # Step 4: Generate explanation
            explanation = self._generate_explanation(query, plan, data, row_count)
            
            return AgentResponse(
                success=True,
                data={
                    "rows": data,
                    "row_count": row_count,
                    "metrics": plan.metrics,
                    "dimensions": plan.dimensions,
                    "date_range": {
                        "start_date": plan.date_range.start_date,
                        "end_date": plan.date_range.end_date
                    }
                },
                explanation=explanation,
                agent_name=self.name,
                raw_query=query
            )
            
        except FileNotFoundError as e:
            logger.error(f"Credentials error: {e}")
            return AgentResponse(
                success=False,
                data=None,
                explanation="",
                error=f"GA4 credentials not found: {str(e)}",
                agent_name=self.name,
                raw_query=query
            )
        except Exception as e:
            logger.error(f"Error executing GA4 query: {e}", exc_info=True)
            return AgentResponse(
                success=False,
                data=None,
                explanation="",
                error=f"Failed to execute GA4 query: {str(e)}",
                agent_name=self.name,
                raw_query=query
            )


# Global instance
analytics_agent = AnalyticsAgent()
