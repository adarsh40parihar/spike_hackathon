import requests
import pandas as pd
import re
from typing import List, Dict, Optional
import json

class GoogleSheetsLoader:
    """
    Google Sheets loader using requests + Sheets API v4 (READ-ONLY).
    Works for PUBLIC spreadsheets.
    """

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("Google Sheets API key is required")

        self.api_key = api_key
        self.spreadsheet_id: Optional[str] = None
        self.sheet_map: Dict[str, int] = {}

    # --------------------------------------------------
    # Public API
    # --------------------------------------------------

    def load_spreadsheet(self, url: str) -> None:
        self.spreadsheet_id = self._extract_sheet_id(url)
        self.sheet_map = self._discover_sheets()

    def get_worksheet_names(self) -> List[str]:
        return list(self.sheet_map.keys())

    def load_worksheet(self, sheet_name: str) -> pd.DataFrame:
        if sheet_name not in self.sheet_map:
            raise ValueError(f"Sheet '{sheet_name}' not found")

        sheet_id = self.sheet_map[sheet_name]
        rows = self._fetch_sheet_rows(sheet_id)
        if not rows or len(rows) < 2:
            return pd.DataFrame()

        return self._parse_rows(rows)

    # --------------------------------------------------
    # Internal helpers
    # --------------------------------------------------

    def _extract_sheet_id(self, url: str) -> str:
        match = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url)
        if not match:
            raise ValueError("Invalid Google Sheets URL")
        return match.group(1)

    # ------------------ IMPORTANT FIX ------------------

    def _discover_sheets(self) -> Dict[str, int]:
        """
        Fetch REAL sheet names using Sheets API metadata.
        """
        url = (
            f"https://sheets.googleapis.com/v4/spreadsheets/"
            f"{self.spreadsheet_id}?key={self.api_key}"
        )

        res = requests.get(url, timeout=15)
        res.raise_for_status()
        data = res.json()

        sheet_map = {}
        for s in data.get("sheets", []):
            props = s.get("properties", {})
            sheet_map[props["title"]] = props["sheetId"]

        return sheet_map

    def _fetch_sheet_rows(self, sheet_id: int) -> List[List[str]]:
        """
        Fetch values via Visualization API (fast + public).
        """
        url = (
            f"https://docs.google.com/spreadsheets/d/"
            f"{self.spreadsheet_id}/gviz/tq"
            f"?gid={sheet_id}&tqx=out:json"
        )
        res = requests.get(url, timeout=15)
        res.raise_for_status()
        payload = self._clean_gviz_json(res.text)
        return self._extract_rows(payload)

    def _clean_gviz_json(self, text: str) -> Dict:
        """
        Extract and parse JSON from Google Visualization response safely.
        """
        match = re.search(r"setResponse\((.*)\);", text, re.S)
        if not match:
            raise ValueError("Invalid gviz response")

        json_text = match.group(1)
        return json.loads(json_text)

    def _extract_rows(self, payload: Dict) -> List[List[str]]:
        table = payload.get("table", {})
        cols = table.get("cols", [])
        rows = table.get("rows", [])

        headers = []
        for i, c in enumerate(cols):
            label = c.get("label", "").strip()
            headers.append(label if label else f"column_{i}")

        data = []
        for r in rows:
            row = []
            for c in r.get("c", []):
                row.append("" if c is None else c.get("v", ""))
            data.append(row)

        return [headers] + data

    # ------------------ PARSING ------------------

    def _parse_rows(self, rows: List[List[str]]) -> pd.DataFrame:
        max_cols = max(len(r) for r in rows)
        normalized = [r + [""] * (max_cols - len(r)) for r in rows]

        headers = [
            h.strip().replace("\n", " ").replace("  ", " ")
            for h in normalized[0]
        ]

        df = pd.DataFrame(normalized[1:], columns=headers)

        # Drop empty rows
        df = df[(df != "").any(axis=1)]

        return df.reset_index(drop=True)
