"""
GA4 Credentials Handler.
Manages loading and validation of Google Analytics credentials.
"""
import json
from pathlib import Path
from typing import Optional

from google.oauth2 import service_account
from google.analytics.data_v1beta import BetaAnalyticsDataClient

from src.config import get_settings


class GA4CredentialsHandler:
    """
    Handles GA4 service account credentials loading and client creation.
    Designed to be evaluator-safe - credentials are loaded at runtime from credentials.json.
    """
    
    _instance: Optional['GA4CredentialsHandler'] = None
    _client: Optional[BetaAnalyticsDataClient] = None
    
    def __new__(cls):
        """Singleton pattern to reuse the same client."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize the credentials handler."""
        settings = get_settings()
        self._credentials_path = Path(settings.credentials_path)
        self._credentials = None
    
    @property
    def credentials_path(self) -> Path:
        """Get the path to credentials file."""
        return self._credentials_path
    
    def validate_credentials_file(self) -> bool:
        """
        Check if credentials.json exists and has valid structure.
        
        Returns:
            bool: True if valid, False otherwise
        """
        if not self._credentials_path.exists():
            return False
        
        try:
            with open(self._credentials_path, 'r') as f:
                creds = json.load(f)
            
            # Check for required service account fields
            required_fields = ['type', 'project_id', 'private_key_id', 'private_key', 'client_email']
            return all(field in creds for field in required_fields)
        except (json.JSONDecodeError, IOError):
            return False
    
    def load_credentials(self) -> service_account.Credentials:
        """
        Load service account credentials from credentials.json.
        
        Returns:
            service_account.Credentials: Google service account credentials
            
        Raises:
            FileNotFoundError: If credentials.json doesn't exist
            ValueError: If credentials file is invalid
        """
        if self._credentials is not None:
            return self._credentials
        
        if not self._credentials_path.exists():
            raise FileNotFoundError(
                f"credentials.json not found at {self._credentials_path}. "
                "Please ensure the GA4 service account credentials file is present at the project root."
            )
        
        if not self.validate_credentials_file():
            raise ValueError(
                "credentials.json is invalid or missing required fields. "
                "Please ensure it's a valid Google service account key file."
            )
        
        self._credentials = service_account.Credentials.from_service_account_file(
            str(self._credentials_path),
            scopes=['https://www.googleapis.com/auth/analytics.readonly']
        )
        
        return self._credentials
    
    def get_client(self) -> BetaAnalyticsDataClient:
        """
        Get or create the GA4 Data API client.
        
        Returns:
            BetaAnalyticsDataClient: GA4 Data API client
        """
        if self._client is None:
            credentials = self.load_credentials()
            self._client = BetaAnalyticsDataClient(credentials=credentials)
        
        return self._client
    
    def reset(self):
        """
        Reset the cached credentials and client.
        Useful for testing or when credentials are updated.
        """
        self._credentials = None
        self._client = None


# Global instance
ga4_credentials = GA4CredentialsHandler()
