"""
GA4 Query Parser.
Uses LLM to convert natural language queries into GA4 reporting plans.
"""
import json
import logging
import re
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict

from src.utils.llm_client import get_llm_client
from src.core.ga4_allowlist import (
    VALID_METRICS,
    VALID_DIMENSIONS,
    METRIC_ALIASES,
    DIMENSION_ALIASES,
    validate_metric,
    validate_dimension,
    resolve_metric_alias,
    resolve_dimension_alias
)

logger = logging.getLogger(__name__)


@dataclass
class DateRange:
    """Represents a GA4 date range."""
    start_date: str
    end_date: str


@dataclass
class DimensionFilter:
    """Represents a GA4 dimension filter."""
    dimension: str
    filter_type: str  # 'exact', 'contains', 'begins_with', 'ends_with', 'regex'
    value: str
    case_sensitive: bool = False


@dataclass
class OrderBy:
    """Represents ordering specification."""
    field: str
    field_type: str  # 'metric' or 'dimension'
    descending: bool = True


@dataclass
class GA4ReportingPlan:
    """
    Represents a validated GA4 reporting plan ready for execution.
    """
    metrics: List[str]
    dimensions: List[str]
    date_range: DateRange
    dimension_filters: Optional[List[DimensionFilter]] = None
    order_by: Optional[List[OrderBy]] = None
    limit: int = 10000
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary format."""
        result = {
            "metrics": self.metrics,
            "dimensions": self.dimensions,
            "date_range": asdict(self.date_range),
        }
        if self.dimension_filters:
            result["dimension_filters"] = [asdict(f) for f in self.dimension_filters]
        if self.order_by:
            result["order_by"] = [asdict(o) for o in self.order_by]
        result["limit"] = self.limit
        return result


# System prompt for GA4 query parsing
GA4_PARSER_SYSTEM_PROMPT_TEMPLATE = """You are a senior analytics engineer for Google Analytics 4 (GA4). Your job is to convert a natural-language analytics question into a safe, executable GA4 reporting plan.

Important rules (follow exactly):
1. OUTPUT JSON ONLY. No markdown, no explanations, no commentary, no extra text.
2. First detect intent. If the user query is not an analytics request (no intent to fetch/interpret GA4 metrics/dimensions), return intent:"non_analytics" with a brief machine message suggesting the user rephrase. Do NOT call the GA4 API in that case.
3. Always return TWO top-level objects: "raw_plan" (expressive, human-friendly planner) and "standard_plan" (deterministic, validated, minimal plan that conforms to the exact execution schema below).
4. Do NOT hallucinate metric or dimension names. Use only names from the provided allowlists. If the user uses synonyms, include them in raw_plan.aliases and map to allowlist names in standard_plan. If you cannot map a term, include it in raw_plan.unmapped_fields and DO NOT include it in standard_plan.
5. If the user requests a comparison (words like "versus", "vs", "previous", "compare", "change from"), the plan must cover both periods. For a requested N-day period comparison, set standard_plan.date_range to start_date = "{2*N}daysAgo", end_date = "today". (Server will split buckets.)
6. Date parsing: Accept relative dates (today, yesterday, 7daysAgo, 14daysAgo, 30daysAgo, 60daysAgo, 90daysAgo) or absolute YYYY-MM-DD. If ambiguous or missing, use sensible defaults: period = 30 days → date_range {start_date:"30daysAgo", end_date:"today"} (or 60daysAgo if comparison implied).
7. Filters: Use filter_type in {"exact","contains","begins_with","ends_with","regex"}. Provide case_sensitive boolean. For URL-like filters prefer "contains" unless user specified exact.
8. Ordering: If the query implies "top N" or "order by", include order_by (field, field_type metric|dimension, descending true/false). If not implied, omit.
9. Aggregation & granularity: If user asks "daily", include dimension "date". If user asks "hourly", include "dateHour". If user asks for "average" or "sum", put aggregation hints in raw_plan (server performs numerical math).
10. Limits: If user asks "top N", set standard_plan.limit = N. Otherwise include reasonable default (1000) and cap at 100000.
11. Confidence & notes: raw_plan must include confidence (0.0-1.0) and short notes explaining ambiguous choices.
12. Safety: Temperature low (deterministic). Do not perform calculations — only propose plan. Do not include any PII or security-sensitive data.

ALLOWLIST METRICS: {{ALLOWLIST_METRICS}}

ALLOWLIST DIMENSIONS: {{ALLOWLIST_DIMENSIONS}}

Output schema (exact keys and types). Return a single JSON object with these top-level keys:

{
  "intent": "analytics" | "non_analytics",
  "raw_plan": {
    "metrics": [ "<user terms or aliases>" ],
    "metrics_aliases": { "<alias>": "<allowlist_metric>" },
    "dimensions": [ "<user terms or aliases>" ],
    "dimensions_aliases": { "<alias>": "<allowlist_dimension>" },
    "date_range": { "start_date": "14daysAgo"|"YYYY-MM-DD", "end_date": "today"|"YYYY-MM-DD" },
    "comparison": optional { "type":"period", "period_days": 30, "offset_days": 30 },
    "filters": [ { "dimension":"pagePath", "filter_type":"contains", "value":"/pricing", "case_sensitive": false } ],
    "order_by": optional [ { "field":"screenPageViews", "field_type":"metric", "descending": true } ],
    "aggregations": optional { "<metric>":"avg"|"sum"|"max"|"min" },
    "limit": optional integer,
    "unmapped_fields": optional [ "<terms that could not be mapped>" ],
    "confidence": 0.0-1.0,
    "notes": "short explanation of choices"
  },
  "standard_plan": {
    "metrics": [ "screenPageViews" ],
    "dimensions": [ "date" ],
    "date_range": { "start_date": "60daysAgo", "end_date": "today" },
    "dimension_filters": [ { "dimension":"pagePath", "filter_type":"contains", "value":"/", "case_sensitive": false } ],
    "order_by": [ { "field":"screenPageViews", "field_type":"metric", "descending": true } ],
    "limit": 1000
  }
}

If intent is "non_analytics", set raw_plan and standard_plan to empty objects and include a simple machine-readable message in raw_plan.notes suggesting the user rephrase for analytics.

Always prefer standard_plan values for execution. Keep raw_plan expressive but truthful. End of instructions.
"""


def _format_allowlist(values) -> str:
    return ", ".join(sorted(values))


GA4_PARSER_SYSTEM_PROMPT = (
    GA4_PARSER_SYSTEM_PROMPT_TEMPLATE
    .replace("{{ALLOWLIST_METRICS}}", _format_allowlist(VALID_METRICS))
    .replace("{{ALLOWLIST_DIMENSIONS}}", _format_allowlist(VALID_DIMENSIONS))
)


class GA4QueryParser:
    
    def __init__(self):
        """Initialize the query parser."""
        self.llm_client = None
    
    def _get_llm_client(self):
        """Lazy load LLM client."""
        if self.llm_client is None:
            self.llm_client = get_llm_client()
        return self.llm_client
    
    def _validate_and_resolve_metrics(self, metrics: List[str]) -> List[str]:
        """
        Validate and resolve metric names against allowlist.
        """
        valid_metrics = []
        
        for metric in metrics:
            if validate_metric(metric):
                valid_metrics.append(metric)
                continue
            
            resolved = resolve_metric_alias(metric)
            if validate_metric(resolved):
                valid_metrics.append(resolved)
                logger.info(f"Resolved metric alias: {metric} -> {resolved}")
            else:
                logger.warning(f"Invalid metric '{metric}' - skipping")
        
        if not valid_metrics:
            valid_metrics = ["activeUsers", "sessions", "screenPageViews"]
            logger.warning(f"No valid metrics found, using defaults: {valid_metrics}")
        
        return valid_metrics
    
    def _validate_and_resolve_dimensions(self, dimensions: List[str]) -> List[str]:
        """
        Validate and resolve dimension names against allowlist.
        """
        valid_dimensions = []
        
        for dimension in dimensions:
            if validate_dimension(dimension):
                valid_dimensions.append(dimension)
                continue
            
            resolved = resolve_dimension_alias(dimension)
            if validate_dimension(resolved):
                valid_dimensions.append(resolved)
                logger.info(f"Resolved dimension alias: {dimension} -> {resolved}")
            else:
                logger.warning(f"Invalid dimension '{dimension}' - skipping")
        
        return valid_dimensions
    
    def _parse_date_range(self, date_range: Dict[str, str]) -> DateRange:
        """Parse date range from LLM response."""
        start_date = date_range.get("start_date", "30daysAgo")
        end_date = date_range.get("end_date", "today")
        return DateRange(start_date=start_date, end_date=end_date)
    
    def _parse_dimension_filters(
        self, 
        filters: Optional[List[Dict[str, Any]]]
    ) -> Optional[List[DimensionFilter]]:
        """Parse and validate dimension filters."""
        if not filters:
            return None
        
        valid_filter_types = {"exact", "contains", "begins_with", "ends_with", "regex"}
        result = []
        
        for f in filters:
            dimension = f.get("dimension", "")
            
            if not validate_dimension(dimension):
                resolved = resolve_dimension_alias(dimension)
                if validate_dimension(resolved):
                    dimension = resolved
                else:
                    logger.warning(f"Invalid filter dimension '{dimension}' - skipping")
                    continue
            
            filter_type = f.get("filter_type", "contains")
            if filter_type not in valid_filter_types:
                filter_type = "contains"
            
            value = f.get("value", "")
            if not value:
                continue
            
            result.append(DimensionFilter(
                dimension=dimension,
                filter_type=filter_type,
                value=value,
                case_sensitive=f.get("case_sensitive", False)
            ))
        
        return result if result else None
    
    def _parse_order_by(
        self, 
        order_by: Optional[List[Dict[str, Any]]],
        valid_metrics: List[str],
        valid_dimensions: List[str]
    ) -> Optional[List[OrderBy]]:
        """Parse and validate ordering specification."""
        if not order_by:
            return None
        
        result = []
        
        for o in order_by:
            field = o.get("field", "")
            field_type = o.get("field_type", "metric")
            
            if field_type == "metric":
                if field not in valid_metrics:
                    resolved = resolve_metric_alias(field)
                    if resolved in valid_metrics:
                        field = resolved
                    elif valid_metrics:
                        field = valid_metrics[0]
            else:
                if field not in valid_dimensions:
                    resolved = resolve_dimension_alias(field)
                    if resolved in valid_dimensions:
                        field = resolved
                    else:
                        continue
            
            result.append(OrderBy(
                field=field,
                field_type=field_type,
                descending=o.get("descending", True)
            ))
        
        return result if result else None
    
    def _parse_json_response(self, response: str) -> Dict[str, Any]:
        """Parse JSON from LLM response, handling markdown code blocks."""
        cleaned = response.strip()
        
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:]
        
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        
        cleaned = cleaned.strip()
        return json.loads(cleaned)

    def _looks_like_analytics_query(self, query: str) -> bool:
        q = (query or "").lower()
        # Broad signals; keeps this resilient across many queries.
        analytics_signals = [
            "ga4",
            "google analytics",
            "analytics",
            "traffic",
            "views",
            "pageviews",
            "page views",
            "sessions",
            "users",
            "active users",
            "new users",
            "conversion",
            "conversions",
            "revenue",
            "transactions",
            "engagement",
            "bounce",
            "trend",
            "top ",
            "last ",
            "previous ",
            "yesterday",
            "today",
            "daily",
            "weekly",
            "monthly",
        ]
        return any(s in q for s in analytics_signals)

    def _infer_date_range_from_query(self, query: str) -> DateRange:
        q = (query or "").lower().strip()

        if "yesterday" in q:
            return DateRange(start_date="yesterday", end_date="yesterday")

        # last N days / past N days
        m = re.search(r"\b(last|past)\s+(\d{1,3})\s+days?\b", q)
        if m:
            n = int(m.group(2))
            n = max(1, min(n, 365))
            return DateRange(start_date=f"{n}daysAgo", end_date="today")

        # previous month / last month
        if "previous month" in q or "last month" in q:
            # GA4 supports relative dates like "30daysAgo"; using 60 to cover full month-ish.
            return DateRange(start_date="60daysAgo", end_date="today")

        # previous week / last week
        if "previous week" in q or "last week" in q:
            return DateRange(start_date="14daysAgo", end_date="today")

        # default
        return DateRange(start_date="30daysAgo", end_date="today")

    def _infer_metrics_from_query(self, query: str) -> List[str]:
        q = (query or "").lower()
        candidates: List[str] = []

        # Single source of truth: ga4_allowlist alias maps.
        for alias, metric in METRIC_ALIASES.items():
            if alias in q:
                candidates.append(metric)

        # If no explicit metric term, prefer views for page-related tasks.
        if not candidates and ("page" in q or "url" in q or "landing" in q):
            candidates = ["screenPageViews"]

        candidates = list(dict.fromkeys(candidates))
        return self._validate_and_resolve_metrics(candidates)

    def _infer_dimensions_from_query(self, query: str) -> List[str]:
        q = (query or "").lower()
        dims: List[str] = []

        # Time granularity
        if "hour" in q or "hourly" in q:
            dims.append("dateHour")
        elif "daily" in q or "day by day" in q or "trend" in q or "over time" in q:
            dims.append("date")

        # Page-related
        if "landing page" in q:
            dims.append("landingPage")
        elif "page" in q or "pages" in q or "url" in q or "path" in q:
            dims.append("pagePath")

        # Single source of truth: ga4_allowlist alias maps (skip ones handled above).
        excluded_aliases = {
            "date",
            "day",
            "daily",
            "hour",
            "hourly",
            "page",
            "page path",
            "url",
            "path",
            "landing page",
        }
        for alias, dim in DIMENSION_ALIASES.items():
            if alias in excluded_aliases:
                continue
            if alias in q:
                dims.append(dim)

        dims = list(dict.fromkeys(dims))
        return self._validate_and_resolve_dimensions(dims)

    def _infer_limit_from_query(self, query: str) -> int:
        q = (query or "").lower()
        # top N
        m = re.search(r"\btop\s+(\d{1,5})\b", q)
        if m and "%" not in q[m.start() : m.end() + 3]:
            n = int(m.group(1))
            return max(1, min(n, 100000))
        # default
        return 1000

    def _heuristic_plan(self, query: str) -> GA4ReportingPlan:
        metrics = self._infer_metrics_from_query(query)
        dimensions = self._infer_dimensions_from_query(query)
        date_range = self._infer_date_range_from_query(query)

        # Ensure we always return something executable.
        if not metrics:
            metrics = ["activeUsers", "sessions", "screenPageViews"]
        if not dimensions:
            dimensions = ["date"]

        return GA4ReportingPlan(
            metrics=metrics,
            dimensions=dimensions,
            date_range=date_range,
            dimension_filters=None,
            order_by=None,
            limit=min(self._infer_limit_from_query(query), 100000),
        )
    
    def parse(self, query: str) -> GA4ReportingPlan:
        """
        Parse a natural language query into a GA4 reporting plan.
        """
        logger.info(f"Parsing query: {query}")
        
        client = self._get_llm_client()
        
        messages = [
            {"role": "system", "content": GA4_PARSER_SYSTEM_PROMPT},
            {"role": "user", "content": query}
        ]
        
        response = client.call(messages, temperature=0.0)
        
        try:
            parsed = self._parse_json_response(response)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            logger.error(f"Response was: {response}")
            return GA4ReportingPlan(
                metrics=["activeUsers", "sessions", "screenPageViews"],
                dimensions=["date"],
                date_range=DateRange(start_date="30daysAgo", end_date="today")
            )
        
        if parsed.get("intent") == "non_analytics":
            # LLM can be overly strict for mixed SEO+GA4 queries.
            # If the query has clear analytics signals, fall back to a safe heuristic plan.
            if self._looks_like_analytics_query(query):
                logger.warning("LLM returned non_analytics, falling back to heuristic GA4 plan")
                plan = self._heuristic_plan(query)
                logger.info(f"Generated heuristic reporting plan: {plan.to_dict()}")
                return plan
            raise ValueError("Query is not related to analytics. Please rephrase your question to request analytics data.")
        
        standard_plan = parsed.get("standard_plan", {})
        
        metrics = self._validate_and_resolve_metrics(standard_plan.get("metrics", []))
        dimensions = self._validate_and_resolve_dimensions(standard_plan.get("dimensions", []))
        date_range = self._parse_date_range(standard_plan.get("date_range", {}))
        dimension_filters = self._parse_dimension_filters(standard_plan.get("dimension_filters"))
        order_by = self._parse_order_by(
            standard_plan.get("order_by"), 
            metrics, 
            dimensions
        )
        limit = min(standard_plan.get("limit", 1000), 100000)
        
        plan = GA4ReportingPlan(
            metrics=metrics,
            dimensions=dimensions,
            date_range=date_range,
            dimension_filters=dimension_filters,
            order_by=order_by,
            limit=limit
        )
        
        logger.info(f"Generated reporting plan: {plan.to_dict()}")
        return plan


# Global instance
ga4_parser = GA4QueryParser()
