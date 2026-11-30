from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "raw"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "semiconductors.duckdb"

TARGET_TICKERS = ["NVDA", "AMD", "TSM", "ASML", "INTC"]

