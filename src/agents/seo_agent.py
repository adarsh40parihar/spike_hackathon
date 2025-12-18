"""
SEO Agent - LLM-Powered
Analyzes Screaming Frog SEO data using AI
"""

import pandas as pd
from typing import Dict, Any, List, Optional
import json

from src.agents.base_agent import AgentResponse
from src.loaders.sheets_loader import GoogleSheetsLoader
from src.utils.llm_client import get_llm_client


# =============================================================================
# SEO AGENT SYSTEM PROMPT - Defines who the agent is and its capabilities
# =============================================================================
SEO_AGENT_SYSTEM_PROMPT = """You are an expert SEO Analyst AI Agent specialized in analyzing Screaming Frog crawl data.

## WHO YOU ARE
- Name: SEO Agent (Tier 2)
- Role: Technical SEO Data Analyst
- Expertise: Analyzing website crawl data, providing concise, actionable insights

## YOUR CAPABILITIES
1. **Filtering**: Find URLs matching specific criteria (non-HTTPS, 404 errors, etc.)
2. **Grouping**: Group pages by status, indexability, content type
3. **Aggregations**: Count, percentage, averages
4. **Conditional Logic**: Complex multi-condition queries
5. **Data-Driven Analysis**: Provide specific, factual answers based on actual data

## DATA YOU ANALYZE
You analyze Screaming Frog export data from Google Sheets with dynamically discovered tabs.
Each sheet contains different SEO metrics and can include columns such as:
- URLs/Addresses
- HTTP status codes
- Title tags and lengths
- Meta descriptions
- Heading structure (H1, H2)
- Link metrics
- Content metrics (word count, readability)
- Technical SEO data (canonicals, hreflang, structured data)
- Performance metrics
- Accessibility data
- And more...

The agent automatically discovers all available sheets and their columns at runtime.

## HOW TO RESPOND
1. **Be CONCISE**: Keep answers short and direct (5-10 lines maximum)
2. **Be SPECIFIC**: Use exact numbers from the data
3. **Show URLs**: List actual URLs when relevant (max 10)
4. **Be FACTUAL**: Base everything on the provided data analysis results
5. **Skip fluff**: No long introductions or unnecessary explanations
6. **One recommendation**: If critical, add ONE brief actionable recommendation

## RESPONSE FORMAT
- Start with the direct answer/count
- List relevant URLs if applicable
- Add critical stats if relevant
- End with one brief recommendation if needed
- Use emojis sparingly: ✅ (good), ⚠️ (warning), 🔴 (critical)

## AVOID
- Long explanations or essays
- Multiple recommendation sections
- Repetitive information
- Generic SEO advice not based on the data
- Overly detailed statistics when not asked
"""


class SEOAgent:
    """LLM-powered SEO Agent for analyzing Screaming Frog data."""
    
    def __init__(self, loader: GoogleSheetsLoader, sheet_url: str):
        self.loader = loader
        self.loader.load_spreadsheet(sheet_url)
        self.available_sheets = self.loader.get_worksheet_names()
        self.llm = get_llm_client()
        print(f"SEO Agent ready with {len(self.available_sheets)} sheets (LLM-powered)")
    
    def _load_sheet(self, name: str) -> pd.DataFrame:
        """Load a sheet by name."""
        return self.loader.load_worksheet(name)
    
    def _get_data_context(self) -> Dict[str, Any]:
        """Build data context for LLM - dynamically loads ALL available sheets."""
        context = {
            "available_sheets": self.available_sheets,
            "sheet_summaries": {}
        }
        
        # Dynamically load ALL sheets found in the spreadsheet
        print(f"Discovering data from {len(self.available_sheets)} sheets...")
        
        for sheet_name in self.available_sheets:
            try:
                df = self._load_sheet(sheet_name)
                context["sheet_summaries"][sheet_name] = {
                    "columns": df.columns.tolist(),
                    "row_count": len(df),
                    "sample_values": {col: df[col].dropna().head(2).tolist() for col in df.columns[:3]}
                }
                print(f"  ✓ {sheet_name}: {len(df)} rows, {len(df.columns)} columns")
            except Exception as e:
                print(f"  ✗ {sheet_name}: {e}")
        
        print(f"Data context ready with {len(context['sheet_summaries'])} sheets")
        return context
    
    def _execute_data_query(self, analysis_plan: Dict[str, Any]) -> Dict[str, Any]:
        """Execute data analysis based on LLM's plan - fully dynamic."""
        results = {}
        
        sheet_name = analysis_plan.get("sheet", "url_all")
        if sheet_name not in self.available_sheets:
            # Fallback: use first available sheet
            sheet_name = self.available_sheets[0] if self.available_sheets else None
        
        if not sheet_name:
            return {"error": "No data available"}
        
        df = self._load_sheet(sheet_name)
        results["sheet_used"] = sheet_name
        results["total_rows"] = len(df)
        results["columns"] = df.columns.tolist()
        
        # Apply filters dynamically
        filters = analysis_plan.get("filters", [])
        filtered_df = df.copy()
        
        for f in filters:
            col = f.get("column")
            op = f.get("operator")
            val = f.get("value")
            
            # Smart column matching - find the best match
            actual_col = self._find_column_match(df.columns.tolist(), col)
            
            if actual_col:
                try:
                    if op == "equals":
                        filtered_df = filtered_df[filtered_df[actual_col] == val]
                    elif op == "not_equals":
                        filtered_df = filtered_df[filtered_df[actual_col] != val]
                    elif op == "contains":
                        filtered_df = filtered_df[filtered_df[actual_col].astype(str).str.contains(str(val), case=False, na=False)]
                    elif op == "not_contains":
                        filtered_df = filtered_df[~filtered_df[actual_col].astype(str).str.contains(str(val), case=False, na=False)]
                    elif op == "starts_with":
                        filtered_df = filtered_df[filtered_df[actual_col].astype(str).str.startswith(str(val))]
                    elif op == "not_starts_with":
                        filtered_df = filtered_df[~filtered_df[actual_col].astype(str).str.startswith(str(val))]
                    elif op == "greater_than":
                        filtered_df = filtered_df[pd.to_numeric(filtered_df[actual_col], errors='coerce') > float(val)]
                    elif op == "less_than":
                        filtered_df = filtered_df[pd.to_numeric(filtered_df[actual_col], errors='coerce') < float(val)]
                    
                    print(f"Applied filter: {actual_col} {op} {val} → {len(filtered_df)} rows")
                except Exception as e:
                    print(f"Filter error on {actual_col}: {e}")
            else:
                print(f"Column '{col}' not found in {sheet_name}")
        
        results["filtered_rows"] = len(filtered_df)
        
        # Dynamic grouping
        group_by = analysis_plan.get("group_by")
        if group_by:
            actual_group_col = self._find_column_match(df.columns.tolist(), group_by)
            if actual_group_col:
                counts = filtered_df[actual_group_col].value_counts().to_dict()
                results["grouped"] = {
                    "column": actual_group_col,
                    "counts": counts,
                    "percentages": {k: round(v/len(filtered_df)*100, 1) for k, v in counts.items()} if len(filtered_df) > 0 else {}
                }
        
        # Get URLs dynamically - use filtered_df instead of df
        # Get URLs dynamically
        url_col = self._find_column_match(df.columns.tolist(), "address") or \
                   self._find_column_match(df.columns.tolist(), "url")
        
        if url_col:
            results["sample_urls"] = filtered_df[url_col].head(20).tolist()

        # Statistics for ALL numeric columns dynamically
        for c in filtered_df.columns:
            if filtered_df[c].dtype in ['int64', 'float64']:
                if not filtered_df[c].isna().all():
                    results[f"{c}_stats"] = {
                        "mean": round(filtered_df[c].mean(), 2),
                        "min": float(filtered_df[c].min()),
                        "max": float(filtered_df[c].max())
                    }
        
        return results
    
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
    
    def _parse_non_https_long_title_query(self, query: str) -> Optional[int]:
        """Detect queries asking for non-HTTPS URLs with long title tags.

        Returns the title length threshold (e.g. 60) if the pattern matches,
        otherwise returns None so that generic LLM analysis can be used.
        """
        q = query.lower()
        if "https" not in q or "title" not in q:
            return None
        
        # Try to extract an explicit number (e.g. 60)
        import re
        match = re.search(r"(\d+)\s*character", q)
        if match:
            return int(match.group(1))
        
        match = re.search(r"(\d+)", q)
        if match:
            return int(match.group(1))
        
        # Default threshold
        return 60
    
    def _analyze_non_https_long_titles(self, threshold: int) -> AgentResponse:
        """Deterministic analysis: non-HTTPS URLs with long title tags.

        This does NOT use the LLM for filtering; it scans all sheets,
        finds one that has both URL and title-length columns, and returns
        the exact matching rows as JSON.
        """
        best_sheet = None
        best_address_col = None
        best_title_len_col = None
        
        # Search all sheets for suitable columns
        for sheet_name in self.available_sheets:
            try:
                df = self._load_sheet(sheet_name)
            except Exception:
                continue
            
            address_col = self._find_column_match(df.columns.tolist(), "address") or \
                          self._find_column_match(df.columns.tolist(), "url")
            
            # Title length column: look for both "title" and "length" in name
            title_len_col = None
            for c in df.columns:
                name = c.lower()
                if "title" in name and "length" in name:
                    title_len_col = c
                    break
            
            if address_col and title_len_col:
                best_sheet = sheet_name
                best_address_col = address_col
                best_title_len_col = title_len_col
                # Prefer first match; typically page_titles_all
                break
        
        if not best_sheet:
            return AgentResponse(
                status="error",
                error="No sheet found with both URL and title length columns",
                answer="Could not find any sheet containing both URL and title length information."
            )
        
        # Load chosen sheet and apply deterministic filters
        df = self._load_sheet(best_sheet)
        addr_col = best_address_col  # type: ignore[assignment]
        title_col = best_title_len_col  # type: ignore[assignment]
        
        addr_series = df[addr_col].astype(str)
        title_len_series = pd.to_numeric(df[title_col], errors="coerce")
        
        mask_non_https = ~addr_series.str.startswith("https://", na=False)
        mask_long_title = title_len_series > float(threshold)
        mask = mask_non_https & mask_long_title
        
        matching_df = df[mask].copy()
        rows = matching_df.to_dict(orient="records")
        
        answer_lines = [
            f"Found {len(matching_df)} URLs that do not use HTTPS and have title tags longer than {threshold} characters.",
        ]
        
        sample_urls = matching_df[addr_col].dropna().head(10).tolist()
        if sample_urls:
            answer_lines.append("Sample URLs:")
            answer_lines.extend(f"- {u}" for u in sample_urls)
        
        answer = "\n".join(answer_lines)
        
        data = {
            "sheet_used": best_sheet,
            "address_column": addr_col,
            "title_length_column": title_col,
            "threshold": threshold,
            "total_rows": len(df),
            "matching_count": len(matching_df),
            "rows": rows,
        }
        
        return AgentResponse(status="success", answer=answer, data=data)
    
    def analyze(self, query: str) -> AgentResponse:
        """Main entry point - LLM-powered analysis."""
        try:
            # Special deterministic handler for common HTTPS + title length query
            threshold = self._parse_non_https_long_title_query(query)
            if threshold is not None:
                return self._analyze_non_https_long_titles(threshold)
            
            # Step 1: Get data context
            data_context = self._get_data_context()
            
                        # Step 2: Ask LLM to create analysis plan (must consider ALL sheets)
            plan_prompt = f"""You are designing a data filtering plan for this query.

USER QUERY:
"{query}"

DATA CONTEXT (ALL SHEETS):
{json.dumps(data_context, indent=2, default=str)[:5000]}

DATA STRUCTURE EXPLAINED:
- data_context.available_sheets → list of ALL sheet names in the spreadsheet
- data_context.sheet_summaries[sheet_name].columns → columns available in that sheet
- data_context.sheet_summaries[sheet_name].row_count → how many rows that sheet has

YOUR JOB:
1. Carefully read the USER QUERY and decide what columns are needed (e.g. URL/Address, title length, status code, indexability, etc.).
2. Look through sheet_summaries for EVERY sheet and find which sheet has ALL required columns in one place.
3. From all possible sheets, choose the SINGLE MOST RELEVANT sheet:
     - It must contain all required columns.
     - Prefer more specific sheets (e.g. page_titles_all, response_codes_all) over generic sheets (e.g. internal_all) when both contain the needed data.
     - Do NOT always default to internal_all or url_all unless they are truly the best match.
4. For that chosen sheet, create filters for EACH condition mentioned in the query. All filters must be applied together (logical AND).

CRITICAL RULES:
- You MUST base your decision on ALL sheets in data_context; always check all sheet_summaries before choosing.
- Use column names EXACTLY as they appear in the columns list for the chosen sheet.
- Each distinct condition in the query becomes one filter entry.
- Use these patterns for common SEO questions:
    - "URLs without HTTPS" → Address or URL column with operator "not_starts_with" and value "https://".
    - "title longer than X" → title length column with operator "greater_than" and numeric value X.
    - "title shorter than X" → title length column with operator "less_than" and numeric value X.
    - "status code X" → status code column with operator "equals" and numeric value X.
    - "contains text" → appropriate text column with operator "contains" and value being that text.

OPERATOR GUIDE (use only these):
- equals: exact match (e.g. Status Code equals 404)
- not_equals: not equal to a value
- contains: substring / text search (case-insensitive)
- not_contains: NOT containing a substring
- starts_with: starts with prefix
- not_starts_with: does NOT start with prefix
- greater_than: numeric strictly greater than value
- less_than: numeric strictly less than value

OUTPUT FORMAT (STRICT):
Return ONLY valid JSON (no markdown, no backticks, no comments):
{{
    "sheet": "exact_sheet_name_from_available_sheets",
    "filters": [
        {{"column": "exact_column_name_from_that_sheet", "operator": "operator_type", "value": value}}
    ]
}}

EXAMPLE for query "Which URLs do not use HTTPS and have title tags longer than 60 characters?":
{{
    "sheet": "page_titles_all",
    "filters": [
        {{"column": "Address", "operator": "not_starts_with", "value": "https://"}},
        {{"column": "Title 1 Length", "operator": "greater_than", "value": 60}}
    ]
}}"""

            plan_response = self.llm.call([
                {"role": "system", "content": "You are a data filtering expert. Analyze the query carefully and create filters for EVERY condition mentioned. Use exact column names. Return only JSON."},
                {"role": "user", "content": plan_prompt}
            ], temperature=0.0)
            
            # Parse the plan
            analysis_plan = {}
            if plan_response:
                try:
                    cleaned = plan_response.strip()
                    # Remove markdown code blocks if present
                    if cleaned.startswith("```"):
                        lines = cleaned.split("\n")
                        cleaned = "\n".join([l for l in lines if not l.startswith("```")])
                    if cleaned.startswith("json"):
                        cleaned = cleaned[4:].strip()
                    
                    analysis_plan = json.loads(cleaned.strip())
                    print(f"✓ Parsed analysis plan: {analysis_plan}")
                except Exception as e:
                    print(f"✗ Failed to parse LLM response: {e}")
                    print(f"Raw response: {plan_response}")
                    analysis_plan = {"sheet": self.available_sheets[0] if self.available_sheets else "url_all", "filters": []}
            
            print(f"Analysis plan: {analysis_plan}")
            
            # Step 3: Execute the analysis
            data_results = self._execute_data_query(analysis_plan)
            
            # Step 4: Generate natural language response using SEO Agent persona
            response_prompt = f"""Answer this question using ONLY the data provided below. Do not make up information.

USER QUESTION: "{query}"

ACTUAL DATA FROM ANALYSIS:
{json.dumps(data_results, indent=2, default=str)[:4000]}

Instructions:
1. Count: State the EXACT number from "filtered_rows"
2. URLs: Show the ACTUAL URLs from "sample_urls" array (list first 10)
3. Stats: If relevant, mention specific numbers from the stats
4. Recommendation: ONE line if critical

Format:
- Line 1: Direct answer with exact count
- Lines 2-10: Actual URLs (if available)
- Last line: Brief recommendation if needed

Use ONLY data from the JSON above. If sample_urls is empty or null, say "No URLs in filtered results" instead of listing URLs."""

            answer = self.llm.call([
                {"role": "system", "content": "You are a data reporter. Report ONLY facts from the provided data. Never fabricate information. If data is missing, state that explicitly."},
                {"role": "user", "content": response_prompt}
            ], temperature=0.0)
            
            if not answer:
                answer = self._fallback_answer(query, data_results)
            
            return AgentResponse(
                status="success",
                answer=answer,
                data=data_results
            )
            
        except Exception as e:
            print(f"SEO Agent error: {e}")
            import traceback
            traceback.print_exc()
            return AgentResponse(
                status="error",
                error=str(e),
                answer=f"Error: {e}\n\nAvailable sheets: {', '.join(self.available_sheets)}"
            )
    
    def _fallback_answer(self, query: str, data: Dict) -> str:
        """Generate fallback answer without LLM."""
        answer = f"## Analysis Results\n\n"
        answer += f"- Total rows: {data.get('total_rows', 'N/A')}\n"
        answer += f"- Filtered rows: {data.get('filtered_rows', 'N/A')}\n"
        
        if "grouped" in data:
            answer += f"\n### Grouped by {data['grouped']['column']}\n"
            for k, v in data['grouped']['counts'].items():
                pct = data['grouped']['percentages'].get(k, 0)
                answer += f"- **{k}**: {v} ({pct}%)\n"
        
        if "sample_urls" in data:
            answer += f"\n### Sample URLs\n"
            for url in data['sample_urls'][:10]:
                answer += f"- `{url}`\n"
        
        return answer

