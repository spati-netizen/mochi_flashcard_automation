"""
Configuration management for Mochi Deck Updater.
Loads sensitive configuration from environment variables for security.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file if it exists
env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path)

class Config:
    """Configuration class for Mochi Deck Updater."""

    # Optional: used by CLI / scripts when no api_key is passed in code
    MOCHI_API_KEY = os.getenv('MOCHI_API_KEY')

    # Optional environment variables with defaults
    EXCEL_FILE_PATH = os.getenv('EXCEL_FILE_PATH', 'data/cards_to_import.xlsx')

    @classmethod
    def validate_config(cls):
        """No required env vars for the Streamlit app (users enter the API key in the UI)."""
        return True

    @classmethod
    def get_api_key(cls):
        """Mochi API key from environment only (for non-Streamlit / scripted use)."""
        if not cls.MOCHI_API_KEY or not str(cls.MOCHI_API_KEY).strip():
            raise ValueError(
                "MOCHI_API_KEY is not set. Use the Streamlit app to enter your key, "
                "or set MOCHI_API_KEY in the environment for CLI usage."
            )
        return str(cls.MOCHI_API_KEY).strip()

    @classmethod
    def get_excel_file_path(cls):
        """Get the default Excel file path."""
        return cls.EXCEL_FILE_PATH

# Export configuration for easy importing
config = Config()
