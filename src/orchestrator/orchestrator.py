from typing import Optional, List, Dict, Any, Literal
import json
import logging
import math
from src.agents.base_agent import AgentResponse
from src.agents.seo_agent import SEOAgent
from src.agents.analytics_agent import AnalyticsAgent
from src.core.ga4_parser import GA4ReportingPlan, OrderBy, ga4_parser
from src.core.ga4_allowlist import validate_metric, resolve_metric_alias
from src.utils.llm_client import get_llm_client

logger = logging.getLogger(__name__)


class Orchestrator:
    
    def __init__(self, seo_agent: Optional[SEOAgent] = None, analytics_agent: Optional[AnalyticsAgent] = None):
        self.seo_agent = seo_agent
        self.analytics_agent = analytics_agent
        self.llm = get_llm_client()
        print(f"Orchestrator initialized - SEO: {seo_agent is not None}, Analytics: {analytics_agent is not None}")

    def _safe_json_from_llm(self, text: str) -> Optional[Dict[str, Any]]:
        if not text:
            return None
        cleaned = str(text).strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            cleaned = "\n".join([l for l in lines if not l.startswith("```")]).strip()
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
        try:
            obj = json.loads(cleaned)
            return obj if isinstance(obj, dict) else {"value": obj}
        except Exception:
            return None

    def _classify_intent_with_llm(self, query: str, property_id: Optional[str]) -> Dict[str, Any]:
        """Use LLM to classify intent and mixed-flow page selection strategy."""

        system = (
            "You are a strict router for an AI agent system. "
            "Classify the user's query intent and (if mixed) how to select GA4 pages before SEO analysis. "
            "Output JSON ONLY. No markdown."
        )

        prompt = f"""Classify intent for the following user query.

USER QUERY:
{query}

CONTEXT:
- propertyId provided: {bool(property_id)}
- Available capabilities:
  - analytics: GA4 Data API reporting (metrics/dimensions/date ranges)
  - seo: analyze pages in an SEO sheet (title/meta/etc)

IMPORTANT:
- intent must be one of: analytics, seo, mixed, unknown
- mixed means: MUST run GA4 first to SELECT pages, then run SEO analysis ONLY on those selected pages
- wants_json must be true ONLY if the user explicitly asked for JSON / machine-readable output. Include the exact phrase from the query in wants_json_evidence.
- For mixed intent, include page_selection describing how to choose pages from GA4:
  - mode: all | top_n | top_percent
  - value: number for top_n, fraction (0-1) for top_percent, null for all
  - metric: which GA4 metric to rank by (e.g., screenPageViews, sessions, activeUsers). If unclear, set null.
  - notes: short string

Return ONLY this JSON schema:
{{
  "intent": "analytics"|"seo"|"mixed"|"unknown",
  "wants_json": true|false,
  "wants_json_evidence": "string or null",
  "page_selection": {{"mode":"all"|"top_n"|"top_percent","value":null|number,"metric":null|string,"notes":"string"}},
  "reason": "short"
}}
"""

        raw = self.llm.call(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            temperature=0.0,
        )

        obj = self._safe_json_from_llm(raw) or {}
        intent = obj.get("intent")
        if intent not in {"analytics", "seo", "mixed", "unknown"}:
            intent = "unknown"

        wants_json = bool(obj.get("wants_json"))
        evidence = obj.get("wants_json_evidence")
        if wants_json:
            ev = (str(evidence) if evidence is not None else "").strip()
            if not ev:
                wants_json = False
                evidence = None
            else:
                # Only accept if evidence is actually present in the query.
                if ev.lower() not in (query or "").lower():
                    wants_json = False
                    evidence = None

        page_selection = obj.get("page_selection")
        if not isinstance(page_selection, dict):
            page_selection = {"mode": "all", "value": None, "metric": None, "notes": ""}
        if page_selection.get("mode") not in {"all", "top_n", "top_percent"}:
            page_selection["mode"] = "all"

        return {
            "intent": intent,
            "wants_json": wants_json,
            "wants_json_evidence": evidence,
            "page_selection": page_selection,
            "reason": obj.get("reason") or "",
        }

    def _extract_pages_from_ga4_rows(self, rows: List[dict]) -> List[str]:
        if not rows:
            return []
        candidates = [
            "pagePath",
            "landingPage",
            "fullPageUrl",
            "unifiedPagePathScreen",
            "unifiedPageScreen",
        ]
        page_key = next((k for k in candidates if k in rows[0]), None)
        if not page_key:
            return []
        pages: List[str] = []
        seen = set()
        for r in rows:
            v = r.get(page_key)
            if not v:
                continue
            s = str(v).strip()
            if not s or s in seen:
                continue
            seen.add(s)
            pages.append(s)
        return pages

    def _select_pages_from_ga4(
        self,
        rows: List[dict],
        *,
        selection: Dict[str, Any],
        metrics: List[str],
    ) -> List[str]:
        """Select pages using a selection strategy from the LLM."""
        pages = self._extract_pages_from_ga4_rows(rows)
        if not pages:
            return []

        page_keys = [
            "pagePath",
            "landingPage",
            "fullPageUrl",
            "unifiedPagePathScreen",
            "unifiedPageScreen",
        ]
        page_key = next((k for k in page_keys if k in rows[0]), None)
        if not page_key:
            return pages

        metric_key = selection.get("metric")
        if metric_key:
            metric_key = resolve_metric_alias(str(metric_key))
            if not validate_metric(metric_key):
                metric_key = None

        if not metric_key:
            # Prefer GA4 plan metrics if present in rows
            for m in (metrics or []):
                if rows and m in rows[0]:
                    metric_key = m
                    break
        if not metric_key:
            metric_key = "screenPageViews" if rows and "screenPageViews" in rows[0] else None
        if not metric_key:
            return pages

        totals: Dict[str, float] = {}
        for r in rows:
            p = str(r.get(page_key, "")).strip()
            if not p:
                continue
            v = r.get(metric_key, 0)
            try:
                fv = float(v)
            except Exception:
                fv = 0.0
            totals[p] = totals.get(p, 0.0) + fv

        ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
        mode = selection.get("mode")
        value = selection.get("value")

        if mode == "top_n":
            try:
                n = int(value)
            except Exception:
                n = 0
            if n > 0:
                return [p for p, _ in ranked[:n]]

        if mode == "top_percent":
            try:
                pct = float(value)
            except Exception:
                pct = 0.0
            pct = max(0.0, min(pct, 1.0))
            if pct > 0.0:
                k = max(1, int(math.ceil(len(ranked) * pct)))
                return [p for p, _ in ranked[:k]]

        return [p for p, _ in ranked]

    def _ensure_page_dimension(self, plan: GA4ReportingPlan) -> GA4ReportingPlan:
        page_dims = {"pagePath", "landingPage", "fullPageUrl", "unifiedPagePathScreen", "unifiedPageScreen"}
        if any(d in page_dims for d in (plan.dimensions or [])):
            return plan

        # Mixed flow requires selecting pages from GA4; ensure we include a page identifier.
        dims = list(dict.fromkeys((plan.dimensions or []) + ["pagePath"]))

        order_by = plan.order_by
        if not order_by and plan.metrics:
            order_by = [OrderBy(field=plan.metrics[0], field_type="metric", descending=True)]

        return GA4ReportingPlan(
            metrics=plan.metrics,
            dimensions=dims,
            date_range=plan.date_range,
            dimension_filters=plan.dimension_filters,
            order_by=order_by,
            limit=plan.limit,
        )
    
    def process_query(self, query: str, property_id: Optional[str] = None) -> AgentResponse:
        route = self._classify_intent_with_llm(query, property_id)
        intent = route.get("intent")
        wants_json = bool(route.get("wants_json"))
        page_selection = route.get("page_selection") or {"mode": "all", "value": None, "metric": None, "notes": ""}
        print(f"Detected intent: {intent}")

        if intent == "unknown":
            return AgentResponse(
                status="error",
                error="unknown_intent",
                answer="I couldn’t confidently determine whether this is an analytics query, an SEO query, or a mixed query. Please rephrase and mention GA4 analytics or SEO explicitly.",
                agent_type="orchestrator",
            )

        # Mixed intent: GA4 -> select pages -> SEO (ONLY those pages)
        if intent == "mixed":
            if not property_id:
                return AgentResponse(
                    status="error",
                    error="propertyId is required for mixed analytics+seo queries",
                    answer="Please include a valid GA4 propertyId so I can select pages from GA4 before running the SEO analysis.",
                    agent_type="orchestrator",
                )
            if not self.analytics_agent or not self.seo_agent:
                return AgentResponse(
                    status="error",
                    error="Both Analytics Agent and SEO Agent are required for mixed queries",
                    answer="Mixed analytics+seo queries require both the Analytics Agent and the SEO Agent to be configured.",
                    agent_type="orchestrator",
                )

            try:
                # 1) GA4: run query and select pages
                plan = self._ensure_page_dimension(ga4_parser.parse(query))
                ga4_resp = self.analytics_agent.analyze(
                    query,
                    property_id,
                    _force_data=True,
                    _plan_override=plan,
                )

                if ga4_resp.status != "success":
                    return AgentResponse(
                        status="error",
                        error=ga4_resp.error or "GA4 query failed",
                        answer=ga4_resp.answer or "GA4 query failed.",
                        agent_type="orchestrator",
                    )

                ga4_data = ga4_resp.data or {}
                rows = ga4_data.get("rows") or []
                pages = self._select_pages_from_ga4(
                    rows,
                    selection=page_selection,
                    metrics=ga4_data.get("metrics") or [],
                )

                if not pages:
                    return AgentResponse(
                        status="success",
                        answer="No data is available for the selected time period, so I can’t select pages for SEO analysis.",
                        data=(ga4_data if wants_json else None),
                        agent_type="orchestrator",
                    )

                # 2) SEO: run analysis ONLY on those pages
                seo_resp = self.seo_agent.analyze(query, url_allowlist=pages)
                seo_resp.agent_type = "seo"

                if wants_json:
                    return AgentResponse(
                        status=seo_resp.status,
                        answer=seo_resp.answer,
                        data={
                            "ga4": ga4_data,
                            "selected_pages": pages,
                            "seo": seo_resp.data,
                        },
                        error=seo_resp.error,
                        agent_type="orchestrator",
                    )

                return AgentResponse(
                    status=seo_resp.status,
                    answer=seo_resp.answer,
                    error=seo_resp.error,
                    agent_type="orchestrator",
                )

            except Exception as e:
                return AgentResponse(
                    status="error",
                    error=str(e),
                    answer=f"Error processing mixed analytics+seo query: {e}",
                    agent_type="orchestrator",
                )
        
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
