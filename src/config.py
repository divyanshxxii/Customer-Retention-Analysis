"""Shared settings: where the database is and where files live."""
import os
from pathlib import Path

from sqlalchemy import create_engine

ROOT = Path(__file__).resolve().parents[1]
RAW_FILE = ROOT / "data" / "raw" / "online_retail_II.xlsx"
SQL_DIR = ROOT / "sql"
OUTPUTS = ROOT / "outputs"
CHARTS = OUTPUTS / "charts"
MODELS = ROOT / "models"
POWERBI = ROOT / "powerbi" / "exports"

try:  # read .env if python-dotenv is installed
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=True)
except ImportError:
    pass

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/retail"
)


def get_engine():
    return create_engine(DATABASE_URL)
