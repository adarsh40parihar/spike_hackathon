"""
Google Sheets Loader - Dynamic with GCP Credentials
Loads data from Google Sheets using Service Account credentials
"""

import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from typing import List, Optional
import re


class GoogleSheetsLoader:
    """Dynamic Google Sheets loader using GCP credentials."""
    
    def __init__(self, credentials_path: str = "credentials.json"):
        self.credentials_path = credentials_path
        self.client: Optional[gspread.Client] = None
        self.spreadsheet: Optional[gspread.Spreadsheet] = None
        self._sheet_names: List[str] = []
        self._worksheets: dict = {}
    
    def _authenticate(self) -> None:
        """Authenticate with Google Sheets API using service account."""
        try:
            scopes = [
                'https://www.googleapis.com/auth/spreadsheets.readonly',
                'https://www.googleapis.com/auth/drive.readonly'
            ]
            creds = Credentials.from_service_account_file(
                self.credentials_path,
                scopes=scopes
            )
            self.client = gspread.authorize(creds)
            print(f"✓ Authenticated with Google Sheets API")
        except Exception as e:
            print(f"✗ Authentication failed: {e}")
            raise
    
    def load_spreadsheet(self, url: str) -> None:
        """Load spreadsheet by URL and discover all sheets dynamically."""
        if not self.client:
            self._authenticate()
        
        sheet_id = self._extract_sheet_id(url)
        
        try:
            self.spreadsheet = self.client.open_by_key(sheet_id)
            print(f"✓ Opened spreadsheet: {self.spreadsheet.title}")
            self._discover_sheets()
        except Exception as e:
            print(f"✗ Failed to open spreadsheet: {e}")
            raise
    
    def _extract_sheet_id(self, url: str) -> str:
        """Extract sheet ID from URL."""
        match = re.search(r'/spreadsheets/d/([a-zA-Z0-9-_]+)', url)
        if match:
            return match.group(1)
        raise ValueError(f"Invalid Google Sheets URL: {url}")
    
    def _discover_sheets(self) -> None:
        """Dynamically discover ALL worksheets from spreadsheet using gspread."""
        print(f"Discovering sheets dynamically...")
        
        try:
            # Get all worksheets directly from API
            worksheets = self.spreadsheet.worksheets()
            
            print(f"  Found {len(worksheets)} total sheets")
            
            for ws in worksheets:
                sheet_name = ws.title
                self._sheet_names.append(sheet_name)
                self._worksheets[sheet_name] = ws
                print(f"    ✓ {sheet_name} ({ws.row_count} rows, {ws.col_count} cols)")
            
            print(f"  ✓ Discovered {len(self._sheet_names)} sheets dynamically")
            
        except Exception as e:
            print(f"  ✗ Failed to discover sheets: {e}")
            raise
    
    def get_worksheet_names(self) -> List[str]:
        """Return list of available sheet names."""
        return self._sheet_names
    
    def load_worksheet(self, name: str, force_refresh: bool = False) -> pd.DataFrame:
        """Load a worksheet as DataFrame using gspread."""
        try:
            # Get worksheet from cache or spreadsheet
            if name in self._worksheets:
                worksheet = self._worksheets[name]
            else:
                worksheet = self.spreadsheet.worksheet(name)
                self._worksheets[name] = worksheet
            
            # Get all values and convert to DataFrame
            data = worksheet.get_all_values()
            
            if not data:
                return pd.DataFrame()
            
            # First row is headers
            headers = data[0]
            rows = data[1:]
            
            df = pd.DataFrame(rows, columns=headers)
            
            # Convert numeric columns
            for col in df.columns:
                try:
                    df[col] = pd.to_numeric(df[col], errors='coerce')  # type: ignore
                except:
                    pass
            
            return df
            
        except Exception as e:
            raise ValueError(f"Could not load sheet '{name}': {e}")
