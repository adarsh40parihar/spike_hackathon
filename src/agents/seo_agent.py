import pandas as pd
from typing import Dict, Any, List, Optional
import json
import re
import threading
import time

from src.agents.base_agent import AgentResponse
from src.loaders.sheets_loader import GoogleSheetsLoader
from src.utils.llm_client import get_llm_client



class SEOAgent:
    
    def __init__(self, loader: GoogleSheetsLoader, sheet_url: str, refresh_interval_seconds: int = 300):
        self.loader = loader
        self.sheet_url = sheet_url
        self.refresh_interval_seconds = max(30, int(refresh_interval_seconds or 300))
        self._stop_refresh = threading.Event()
        self._last_refresh_ts = 0.0

        self.loader.load_spreadsheet(sheet_url)
        self.available_sheets = self.loader.get_worksheet_names()
        self.llm = get_llm_client()
        self.allowed_operators = {
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "not_starts_with",
            "greater_than",
            "less_than",
        }

        print(f"SEO Agent ready with {len(self.available_sheets)} sheets")
        print(f"  → LLM: Query planning & response formatting")
        print(f"  → Python: Data operations (single source of truth)")

        # Background refresh job: keep sheet metadata up to date
        self._start_refresh_job()

    def _refresh_spreadsheet_metadata(self) -> None:
        """Refresh spreadsheet sheet list (safe, best-effort)."""
        try:
            self.loader.load_spreadsheet(self.sheet_url)
            self.available_sheets = self.loader.get_worksheet_names()
            self._last_refresh_ts = time.time()
        except Exception as e:
            # Best-effort refresh; don't break queries
            print(f"[SEO Agent] Sheet refresh failed: {e}")

    def _refresh_loop(self) -> None:
        while not self._stop_refresh.is_set():
            time.sleep(self.refresh_interval_seconds)
            if self._stop_refresh.is_set():
                break
            self._refresh_spreadsheet_metadata()

    def _start_refresh_job(self) -> None:
        t = threading.Thread(target=self._refresh_loop, name="seo-sheets-refresh", daemon=True)
        t.start()
    
    def _load_sheet(self, name: str) -> pd.DataFrame:
        """Load a sheet by name."""
        return self.loader.load_worksheet(name)
    
    def _get_data_context(self) -> Dict[str, Any]:
        context = {
            "available_sheets": self.available_sheets,
            "sheet_summaries": {}
        }
        
        print(f"[Python] Loading schema from {len(self.available_sheets)} sheets...")
        
        for sheet_name in self.available_sheets:
            try:
                df = self._load_sheet(sheet_name)
                context["sheet_summaries"][sheet_name] = {
                    "columns": df.columns.tolist(),
                    "first_column": df.columns.tolist()[0] if len(df.columns) > 0 else None,
                    "row_count": len(df),
                    "sample_values": {col: df[col].dropna().head(2).tolist() for col in df.columns[:3]}
                }
                print(f"  ✓ {sheet_name}: {len(df)} rows, {len(df.columns)} columns")
            except Exception as e:
                print(f"  ✗ {sheet_name}: {e}")
        
        print(f"[Python] Schema ready - {len(context['sheet_summaries'])} sheets available")
        return context

    def _tokenize(self, text: str) -> List[str]:
        tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
        stopwords = {
            "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with", "from", "by", "at",
            "is", "are", "was", "were", "be", "been", "this", "that", "these", "those",
            "show", "list", "find", "give", "me", "all", "pages", "page", "urls", "url",
            "count", "how", "many",
        }
        return [t for t in tokens if t not in stopwords and len(t) > 1]

    def _text_score(self, query_tokens: List[str], text: Optional[str]) -> float:
        if not text:
            return 0.0
        hay = str(text).lower()
        score = 0.0
        for t in query_tokens:
            if t == hay:
                score += 3.0
            elif t in hay:
                score += 1.0
        return score

    def _rank_sheets_for_query(self, query: str, data_context: Dict[str, Any], top_k: int = 6) -> List[Dict[str, Any]]:
        query_tokens = self._tokenize(query)
        summaries: Dict[str, Any] = data_context.get("sheet_summaries", {}) or {}

        ranked: List[Dict[str, Any]] = []
        for sheet_name, summary in summaries.items():
            columns: List[str] = summary.get("columns") or []
            first_column: Optional[str] = summary.get("first_column")

            score_first = self._text_score(query_tokens, first_column) * 5.0
            score_cols = sum(sorted((self._text_score(query_tokens, c) for c in columns), reverse=True)[:6])
            score = score_first + score_cols

            ranked.append(
                {
                    "sheet": sheet_name,
                    "score": round(score, 3),
                    "first_column": first_column,
                    "columns": columns,
                    "why": {
                        "score_first_column": round(score_first, 3),
                        "score_other_columns": round(score_cols, 3),
                    },
                }
            )

        ranked.sort(key=lambda x: x["score"], reverse=True)
        return ranked[: max(1, top_k)]

    def _normalize_plan_to_queries(self, plan: Dict[str, Any]) -> List[Dict[str, Any]]:
        if not isinstance(plan, dict):
            raise ValueError("Plan must be a JSON object")

        if plan.get("error"):
            raise ValueError(str(plan.get("error")))

        if isinstance(plan.get("queries"), list):
            raw_queries = plan["queries"]
        else:
            raw_queries = [plan]

        normalized: List[Dict[str, Any]] = []
        for q in raw_queries:
            if not isinstance(q, dict):
                continue
            normalized.append(
                {
                    "sheet": q.get("sheet"),
                    "filters": q.get("filters", []),
                    "group_by": q.get("group_by"),
                    "justification": q.get("justification"),
                }
            )

        if not normalized:
            raise ValueError("No valid queries found in plan")

        return normalized
    
    def _execute_data_query(
        self,
        analysis_plan: Dict[str, Any],
        *,
        include_url_values: bool = False,
        url_allowlist: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        results = {}
        
        sheet_name = analysis_plan.get("sheet")
        if not sheet_name:
            return {"error": "Plan missing required field: sheet", "filtered_rows": 0, "sample_urls": []}

        if sheet_name not in self.available_sheets:
            return {
                "error": f"Invalid sheet name: {sheet_name}",
                "filtered_rows": 0,
                "sample_urls": [],
            }
        
        if not sheet_name:
            return {"error": "No data available", "filtered_rows": 0, "sample_urls": []}
        
        # [PYTHON] Fetch data from live spreadsheet
        df = self._load_sheet(sheet_name)
        results["sheet_used"] = sheet_name
        results["total_rows"] = len(df)
        results["columns"] = df.columns.tolist()

        # Optional: restrict analysis to a GA4-selected set of pages (mixed intent only).
        if url_allowlist is not None:
            allowlist = [str(x).strip() for x in (url_allowlist or []) if str(x).strip()]
            if not allowlist:
                return {
                    "error": "No GA4 pages provided for SEO filtering",
                    "sheet_used": sheet_name,
                    "total_rows": len(df),
                    "columns": df.columns.tolist(),
                    "filtered_rows": 0,
                    "applied_filters": [],
                    "sample_urls": [],
                }

            url_col = (
                self._find_column_match(df.columns.tolist(), "address")
                or self._find_column_match(df.columns.tolist(), "url")
                or self._find_column_match(df.columns.tolist(), "page")
            )
            if not url_col:
                return {
                    "error": "Could not find a URL/address column to restrict SEO analysis to GA4-selected pages",
                    "sheet_used": sheet_name,
                    "total_rows": len(df),
                    "columns": df.columns.tolist(),
                    "filtered_rows": 0,
                    "applied_filters": [],
                    "sample_urls": [],
                }

            pattern = "|".join(re.escape(p) for p in allowlist)
            df = df[df[url_col].astype(str).str.contains(pattern, case=False, na=False)].copy()
            results["ga4_page_filter"] = {
                "url_column": url_col,
                "pages_count": len(allowlist),
                "rows_after_page_filter": len(df),
            }
            results["total_rows"] = len(df)
        
        # [PYTHON] Apply filters - all filtering logic executed by Python
        filters = analysis_plan.get("filters", [])
        filtered_df = df.copy()
        applied_filters = []
        
        for f in filters:
            col = f.get("column")
            op = f.get("operator")
            val = f.get("value")

            if op and op not in self.allowed_operators:
                return {
                    "error": f"Invalid operator '{op}'. Allowed: {sorted(self.allowed_operators)}",
                    "sheet_used": sheet_name,
                    "total_rows": len(df),
                    "columns": df.columns.tolist(),
                    "filtered_rows": 0,
                    "applied_filters": applied_filters,
                    "sample_urls": [],
                }
            
            # [PYTHON] Validate column exists (exact match only; case-insensitive)
            actual_col = self._resolve_exact_column(df.columns.tolist(), col)
            
            if actual_col:
                try:
                    # [PYTHON] Execute filter operation
                    if op == "equals":
                        # Prefer numeric compare when possible; otherwise compare as strings.
                        try:
                            numeric_value = float(str(val).strip())
                            series_numeric = pd.to_numeric(filtered_df[actual_col], errors="coerce")
                            if series_numeric.notna().any():
                                filtered_df = filtered_df[series_numeric == numeric_value]
                            else:
                                filtered_df = filtered_df[
                                    filtered_df[actual_col].astype(str).str.strip() == str(val).strip()
                                ]
                        except Exception:
                            filtered_df = filtered_df[
                                filtered_df[actual_col].astype(str).str.strip() == str(val).strip()
                            ]
                    elif op == "not_equals":
                        try:
                            numeric_value = float(str(val).strip())
                            series_numeric = pd.to_numeric(filtered_df[actual_col], errors="coerce")
                            if series_numeric.notna().any():
                                filtered_df = filtered_df[series_numeric != numeric_value]
                            else:
                                filtered_df = filtered_df[
                                    filtered_df[actual_col].astype(str).str.strip() != str(val).strip()
                                ]
                        except Exception:
                            filtered_df = filtered_df[
                                filtered_df[actual_col].astype(str).str.strip() != str(val).strip()
                            ]
                    elif op == "contains":
                        filtered_df = filtered_df[filtered_df[actual_col].astype(str).str.contains(str(val), case=False, na=False)]
                    elif op == "not_contains":
                        filtered_df = filtered_df[~filtered_df[actual_col].astype(str).str.contains(str(val), case=False, na=False)]
                    elif op == "starts_with":
                        filtered_df = filtered_df[filtered_df[actual_col].astype(str).str.startswith(str(val), na=False)]
                    elif op == "not_starts_with":
                        filtered_df = filtered_df[~filtered_df[actual_col].astype(str).str.startswith(str(val), na=False)]
                    elif op == "greater_than":
                        try:
                            threshold = float(str(val).strip())
                        except Exception:
                            return {
                                "error": f"Invalid numeric value for greater_than: {val}",
                                "sheet_used": sheet_name,
                                "total_rows": len(df),
                                "columns": df.columns.tolist(),
                                "filtered_rows": 0,
                                "applied_filters": applied_filters,
                                "sample_urls": [],
                            }
                        filtered_df = filtered_df[pd.to_numeric(filtered_df[actual_col], errors='coerce') > threshold]
                    elif op == "less_than":
                        try:
                            threshold = float(str(val).strip())
                        except Exception:
                            return {
                                "error": f"Invalid numeric value for less_than: {val}",
                                "sheet_used": sheet_name,
                                "total_rows": len(df),
                                "columns": df.columns.tolist(),
                                "filtered_rows": 0,
                                "applied_filters": applied_filters,
                                "sample_urls": [],
                            }
                        filtered_df = filtered_df[pd.to_numeric(filtered_df[actual_col], errors='coerce') < threshold]
                    
                    applied_filters.append({"column": actual_col, "operator": op, "value": val, "rows_after": len(filtered_df)})
                    print(f"[Python] Filter applied: {actual_col} {op} {val} → {len(filtered_df)} rows")
                except Exception as e:
                    print(f"[Python] Filter error on {actual_col}: {e}")
            else:
                return {
                    "error": f"Missing column: '{col}'. Use exact column names from the sheet schema.",
                    "sheet_used": sheet_name,
                    "total_rows": len(df),
                    "columns": df.columns.tolist(),
                    "filtered_rows": 0,
                    "applied_filters": applied_filters,
                    "sample_urls": [],
                    "missing_columns": [col],
                }
        
        # [PYTHON] Compute final counts
        results["filtered_rows"] = len(filtered_df)
        results["applied_filters"] = applied_filters
        
        # [PYTHON] Handle grouping if requested
        group_by = analysis_plan.get("group_by")
        if group_by:
            actual_group_col = self._resolve_exact_column(df.columns.tolist(), group_by)
            if actual_group_col:
                counts = filtered_df[actual_group_col].value_counts().to_dict()
                results["grouped"] = {
                    "column": actual_group_col,
                    "counts": counts,
                    "percentages": {k: round(v/len(filtered_df)*100, 1) for k, v in counts.items()} if len(filtered_df) > 0 else {}
                }
        
        # [PYTHON] Extract sample URLs from filtered results
        url_col = self._find_column_match(df.columns.tolist(), "address") or \
                   self._find_column_match(df.columns.tolist(), "url")
        
        if url_col:
            results["sample_urls"] = filtered_df[url_col].head(20).tolist()
            if include_url_values:
                url_series = filtered_df[url_col].dropna().astype(str)
                limit = 20000
                results["filtered_url_values"] = url_series.head(limit).tolist()
                results["filtered_url_values_truncated"] = len(url_series) > limit
        else:
            results["sample_urls"] = []
        
        print(f"[Python] Query complete: {results['filtered_rows']}/{results['total_rows']} rows match")
        return results

    def _resolve_exact_column(self, columns: List[str], target: Optional[str]) -> Optional[str]:
        if not target:
            return None

        target_norm = target.strip().lower()
        matches = [c for c in columns if c.strip().lower() == target_norm]
        if len(matches) == 1:
            return matches[0]
        return None
    
    def _find_column_match(self, columns: List[str], target: str) -> Optional[str]:
        """Smart column matching - handles variations and typos."""
        if not target:
            return None
        
        target_lower = target.lower().strip()
        
        # Exact match first
        for col in columns:
            if col.lower() == target_lower:
                return col
        
        # Partial match (target in column name)
        for col in columns:
            if target_lower in col.lower():
                return col
        
        # Reverse partial match (column name in target)
        for col in columns:
            if col.lower() in target_lower:
                return col
        
        return None

    def _wants_json_output(self, query: str) -> bool:
        """Decide output format based on explicit user request.

        Rule: return JSON only if user explicitly asks for JSON/machine-readable output.
        """
        q = (query or "").lower()
        return (
            "json" in q
            or "machine readable" in q
            or "machine-readable" in q
            or "as json" in q
            or "in json" in q
            or "return json" in q
            or "output json" in q
        )

    def _clean_plain_text(self, text: str) -> str:
        """Clean LLM output into natural plain text (no markdown artifacts)."""
        if not text:
            return ""

        s = str(text).strip()

        # Convert escaped sequences to real whitespace/newlines
        s = s.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\t", " ")

        # Remove common markdown tokens
        s = s.replace("**", "").replace("__", "").replace("`", "")
        s = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", s)

        # Remove accidental '/n' artifacts if produced
        s = s.replace("/n", " ")

        # Collapse excessive blank lines
        s = re.sub(r"\n{3,}", "\n\n", s).strip()
        return s

    def _safe_json_from_llm(self, text: str) -> Optional[Dict[str, Any]]:
        """Parse JSON returned by the LLM (handles fenced outputs)."""
        if not text:
            return None
        cleaned = str(text).strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            cleaned = "\n".join([l for l in lines if not l.startswith("```")]).strip()
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
        try:
            obj = json.loads(cleaned)
            if isinstance(obj, dict):
                return obj
            return {"value": obj}
        except Exception:
            return None
    
    def analyze(self, query: str, url_allowlist: Optional[List[str]] = None) -> AgentResponse:
        try:
            # Best-effort: if refresh loop hasn't run yet, refresh once per interval.
            if (time.time() - self._last_refresh_ts) > self.refresh_interval_seconds:
                self._refresh_spreadsheet_metadata()
            print(f"\n{'='*60}")
            print(f"[SEO Agent] Processing query: {query[:80]}...")
            print(f"{'='*60}")
            
            data_context = self._get_data_context()
            candidates = self._rank_sheets_for_query(query, data_context, top_k=6)
            candidate_names = [c["sheet"] for c in candidates]
            candidate_summaries = {}
            for name in candidate_names:
                s = (data_context.get("sheet_summaries", {}) or {}).get(name) or {}
                # Keep prompt compact and avoid truncating important column lists
                candidate_summaries[name] = {
                    "first_column": s.get("first_column"),
                    "columns": s.get("columns") or [],
                    "row_count": s.get("row_count"),
                }
            
            print(f"\n[LLM] Creating analysis plan...")
            
            plan_prompt = f"""You are an SEO Analysis AI Agent. Your role is STRICTLY LIMITED to creating an analysis plan.

IMPORTANT: You do NOT perform calculations. You do NOT access data directly.
Python is the SINGLE SOURCE OF TRUTH for all data operations.

YOUR TASK:
Understand this SEO question and create a structured analysis plan that Python will execute.

USER'S SEO QUESTION:
"{query}"

AVAILABLE DATA (from Python):
Python ranked sheets using the FIRST COLUMN (highest weight) + other columns.
You MUST select sheet(s) ONLY from this candidate list.

CANDIDATE SHEETS (ranked):
{json.dumps(candidates, default=str)}

SCHEMA FOR CANDIDATES:
{json.dumps(candidate_summaries, default=str)}

ANALYSIS PLAN RULES:

1. Identify ALL SEO conditions in the query (e.g., non-HTTPS, 404 errors, long titles, missing meta)
2. Choose the best sheet(s) ONLY from the candidate list above
3. Your choice MUST be justified referencing the first column + required columns
4. Each condition = exactly one filter
5. Use EXACT column names from the schema above
6. Use ONLY these operators:
   - equals, not_equals
   - contains, not_contains  
   - starts_with, not_starts_with
   - greater_than, less_than

COMMON SEO PATTERNS:
- "non-HTTPS URLs" → column containing Address/URL, operator: not_starts_with, value: "https://"
- "404 errors" → Status Code column, operator: equals, value: 404
- "title longer than 60" → Title Length column, operator: greater_than, value: 60
- "missing meta description" → Meta Description column, operator: equals, value: ""
- "indexable pages" → Indexability column, operator: equals, value: "Indexable"

OUTPUT FORMAT (STRICT JSON ONLY - no markdown, no explanation):
Option A (single sheet):
{{
  "sheet": "exact_sheet_name_from_available_sheets",
  "filters": [
    {{"column": "exact_column_name", "operator": "operator_name", "value": "value"}}
    ],
    "justification": "Why this sheet is best (reference first column + needed columns)"
}}

Option B (multiple sheets needed):
{{
    "queries": [
        {{
            "sheet": "sheet_name_1",
            "filters": [{{"column": "...", "operator": "...", "value": "..."}}],
            "group_by": null,
            "justification": "Why sheet 1 is needed"
        }},
        {{
            "sheet": "sheet_name_2",
            "filters": [{{"column": "...", "operator": "...", "value": "..."}}],
            "group_by": null,
            "justification": "Why sheet 2 is needed"
        }}
    ],
    "combine": {{"method": "separate"}}
}}

COMBINE METHODS:
- "separate": report per sheet (default)
- "intersection": use when ALL conditions must be true but require different sheets; Python will intersect URLs
- "union": use when you want URLs matching ANY of the sheet-level conditions; Python will union URLs

IF REQUIRED COLUMN MISSING:
{{
  "error": "Cannot find column for [X] in any sheet",
  "sheet": null,
  "filters": []
}}

Return ONLY the JSON object."""

            plan_response = self.llm.call([
                {"role": "system", "content": "You are an SEO query planner. Output ONLY valid JSON analysis plans. Never perform calculations. Never invent data. Never add markdown or explanations."},
                {"role": "user", "content": plan_prompt}
            ], temperature=0.0)
            
            # Parse the plan
            analysis_plan = {}
            if plan_response:
                try:
                    cleaned = plan_response.strip()
                    if cleaned.startswith("```"):
                        lines = cleaned.split("\n")
                        cleaned = "\n".join([l for l in lines if not l.startswith("```")])
                    if cleaned.startswith("json"):
                        cleaned = cleaned[4:].strip()
                    
                    analysis_plan = json.loads(cleaned.strip())
                    print(f"[LLM] Analysis plan created: {json.dumps(analysis_plan, indent=2)}")

                    # Normalize and validate plan strictly
                    plan_queries = self._normalize_plan_to_queries(analysis_plan)
                    for pq in plan_queries:
                        if pq.get("sheet") not in candidate_names:
                            return AgentResponse(
                                status="error",
                                error="invalid_sheet_selection",
                                answer=(
                                    f"Cannot complete query: LLM selected sheet '{pq.get('sheet')}', "
                                    f"which is not in Python's candidate list."
                                ),
                                data={"python_candidates": candidates, "llm_plan": analysis_plan},
                            )
                        
                except Exception as e:
                    print(f"[LLM] Failed to parse response: {e}")
                    return AgentResponse(
                        status="error",
                        error="invalid_plan_json",
                        answer="LLM returned invalid JSON for the analysis plan. No analysis performed."
                    )
            
            print(f"\n[Python] Executing analysis plan...")
            plan_queries = self._normalize_plan_to_queries(analysis_plan)
            per_sheet_results: List[Dict[str, Any]] = []
            for pq in plan_queries:
                res = self._execute_data_query(pq, include_url_values=True, url_allowlist=url_allowlist)
                per_sheet_results.append({"plan": pq, "results": res})

            # If any per-sheet execution errored, fail fast (Python is source of truth)
            for item in per_sheet_results:
                if item.get("results", {}).get("error"):
                    return AgentResponse(
                        status="error",
                        error=item["results"]["error"],
                        answer=f"Cannot complete query: {item['results']['error']}",
                        data={"python_candidates": candidates, "queries": per_sheet_results},
                    )

            if len(per_sheet_results) == 1:
                data_results = per_sheet_results[0]["results"]
                data_results["sheet_justification"] = per_sheet_results[0]["plan"].get("justification")
                data_results["python_candidates"] = candidates
            else:
                combine = analysis_plan.get("combine", {"method": "separate"})
                combine_method = (combine or {}).get("method", "separate")

                combined = None
                if combine_method in {"intersection", "union"}:
                    url_sets = []
                    truncated = False
                    for item in per_sheet_results:
                        r = item.get("results", {})
                        if r.get("filtered_url_values_truncated"):
                            truncated = True
                        values = r.get("filtered_url_values")
                        if not isinstance(values, list):
                            values = []
                        url_sets.append(set(str(v) for v in values if v))

                    if truncated:
                        combined = {
                            "method": combine_method,
                            "error": "URL list too large to safely combine (truncated). Use separate or add narrower filters.",
                        }
                    else:
                        if combine_method == "intersection":
                            combined_set = set.intersection(*url_sets) if url_sets else set()
                        else:
                            combined_set = set.union(*url_sets) if url_sets else set()

                        sample = list(sorted(combined_set))[:10]
                        combined = {
                            "method": combine_method,
                            "combined_filtered_count": len(combined_set),
                            "sample_urls": sample,
                            "source_sheets": [i.get("plan", {}).get("sheet") for i in per_sheet_results],
                        }

                # Strip potentially large URL lists before sending to LLM
                for item in per_sheet_results:
                    r = item.get("results", {})
                    if isinstance(r, dict):
                        r.pop("filtered_url_values", None)
                        r.pop("filtered_url_values_truncated", None)

                data_results = {
                    "python_candidates": candidates,
                    "queries": per_sheet_results,
                    "combine": combine,
                    "combined": combined,
                }
            
            wants_json = self._wants_json_output(query)

            response_prompt = f"""You are an SEO Analysis AI Agent reporting results computed by Python.

CRITICAL: Python is the SINGLE SOURCE OF TRUTH for data. Use ONLY Python's computed results.
You MAY perform reasoning and arithmetic (e.g., compute a percentage) ONLY from Python numbers.
Do NOT invent data. Do NOT assume anything not present.

USER'S QUESTION: "{query}"

PYTHON'S COMPUTED RESULTS:
{json.dumps(data_results, indent=2, default=str)[:4500]}

REPORTING RULES:

1. Use ONLY the numbers from Python's results above
2. If results contain "combined" with combined_filtered_count: report that number and list combined.sample_urls (max 10)
3. Otherwise if results contain "queries": report per sheet (each has results.filtered_rows and results.sample_urls)
4. If results are single-sheet: use filtered_rows and sample_urls (and mention sheet_justification if present)
5. If filtered_rows is 0: State "No URLs match the specified criteria."
6. If sample_urls is empty: State "No sample URLs available."
7. Mention the sheet selection justification (from sheet_justification or plan.justification) in 1 short clause
8. Keep response under 10 lines

DERIVED METRICS:
- If the user asks for a percentage/percent, compute it from Python numbers.
    - Single sheet: percentage = (filtered_rows / total_rows) * 100
    - Multi-sheet per sheet: percentage_i = (results.filtered_rows / results.total_rows) * 100
    - If required fields are missing, explicitly say you cannot compute the percentage.
- If the user asks for an assessment (good/average/poor), you must:
    - base it on the computed percentage you just calculated
    - say it's a heuristic judgment
    - avoid generic advice

RESPONSE FORMAT:
Line 1: Direct answer with exact count from filtered_rows
Lines 2-8: List actual URLs from sample_urls (if available)
Line 9-10: One brief factual observation if relevant

FORBIDDEN:
- Inventing URLs or counts not in Python's results
- Performing your own calculations
- Generic SEO advice not backed by the data above
- Responses longer than 10 lines"""

            if wants_json:
                json_prompt = (
                    response_prompt
                    + "\n\nOUTPUT RULE: Return ONLY valid JSON (no markdown, no extra text)."
                    + "\nIf you cannot answer, still return JSON with an 'error' field."
                )
                answer = self.llm.call(
                    [
                        {
                            "role": "system",
                            "content": "Return ONLY valid JSON. No markdown. No extra text.",
                        },
                        {"role": "user", "content": json_prompt},
                    ],
                    temperature=0.0,
                )

                parsed = self._safe_json_from_llm(answer)
                if parsed is None:
                    # Fallback: wrap Python results as JSON if LLM didn't comply
                    answer = json.dumps({"result": data_results}, ensure_ascii=False)
            else:
                text_prompt = (
                    response_prompt
                    + "\n\nOUTPUT RULE: Return plain text only (no JSON, no markdown, no asterisks, no backticks)."
                    + "\nDo not repeat the user's question. Keep it concise."
                )
                answer = self.llm.call(
                    [
                        {
                            "role": "system",
                            "content": (
                                "Write a clean, concise plain-text SEO answer. "
                                "No markdown (no **, no #, no backticks). No JSON unless explicitly asked."
                            ),
                        },
                        {"role": "user", "content": text_prompt},
                    ],
                    temperature=0.0,
                )
                answer = self._clean_plain_text(answer)
            completeness_prompt = f"""You are validating an SEO answer for completeness.

USER QUESTION:
"{query}"

PYTHON RESULTS (source of truth):
{json.dumps(data_results, indent=2, default=str)[:4500]}

CURRENT ANSWER:
{answer}

TASK:
1) List the explicit sub-questions the user asked.
2) Mark whether CURRENT ANSWER addresses each.
3) If anything is missing, produce a revised answer (<= 10 lines) that fully answers using ONLY Python results.

OUTPUT FORMAT (STRICT JSON ONLY):
{{
  "subquestions": ["..."],
  "coverage": [{{"subquestion": "...", "covered": true/false, "why": "brief"}}],
  "missing": ["..."],
  "complete": true/false,
  "revised_answer": "string (<= 10 lines)"
}}
"""

            checker = self.llm.call(
                [
                    {
                        "role": "system",
                        "content": "You are a strict completeness checker. Output ONLY valid JSON.",
                    },
                    {"role": "user", "content": completeness_prompt},
                ],
                temperature=0.0,
            )

            if checker:
                try:
                    cleaned = checker.strip()
                    if cleaned.startswith("```"):
                        lines = cleaned.split("\n")
                        cleaned = "\n".join([l for l in lines if not l.startswith("```")])
                    if cleaned.startswith("json"):
                        cleaned = cleaned[4:].strip()
                    obj = json.loads(cleaned)
                    if isinstance(obj, dict) and obj.get("complete") is False and obj.get("revised_answer"):
                        answer = str(obj["revised_answer"]).strip()
                except Exception:
                    pass

            if not wants_json:
                answer = self._clean_plain_text(answer)
            
            if not answer:
                answer = self._fallback_answer(query, data_results)
            
            print(f"\n[SEO Agent] Analysis complete")
            print(f"{'='*60}\n")
            
            return AgentResponse(
                status="success",
                answer=answer,
                data=data_results if wants_json else None,
            )
            
        except Exception as e:
            print(f"[SEO Agent] Error: {e}")
            import traceback
            traceback.print_exc()
            return AgentResponse(
                status="error",
                error=str(e),
                answer=f"Error processing query: {e}"
            )
    
    def _fallback_answer(self, query: str, data: Dict) -> str:
        """
        [PYTHON] Generate fallback answer when LLM fails.
        Uses only Python-computed data, no fabrication.
        """
        lines = []
        lines.append(f"Found {data.get('filtered_rows', 0)} matching rows out of {data.get('total_rows', 0)} total.")
        
        if data.get("sample_urls"):
            lines.append("\nSample URLs:")
            for url in data['sample_urls'][:10]:
                lines.append(f"{url}")
        else:
            lines.append("\nNo sample URLs available in results.")
        
        return "\n".join(lines)

