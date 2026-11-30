import logging
from typing import List
import duckdb
import pandas as pd
import yfinance as yf

try:
    from src.config import DB_PATH, TARGET_TICKERS
except ImportError:
    from config import DB_PATH, TARGET_TICKERS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(message)s"
)


class FinancialDataExtractor:
    """Gère l'extraction des données financières et taux de change via Yahoo Finance."""

    def __init__(self, tickers: List[str]):
        self.tickers = tickers

    def fetch_quarterly_financials(self, ticker_symbol: str) -> pd.DataFrame:
        """Récupère et transpose les états financiers trimestriels pour un ticker donné."""
        logging.info(f"Extraction des comptes de résultat trimestriels pour : {ticker_symbol}")
        ticker_obj = yf.Ticker(ticker_symbol)
        financials = ticker_obj.quarterly_income_stmt

        if financials.empty:
            logging.warning(f"Aucune donnée financière trimestrielle trouvée pour {ticker_symbol}")
            return pd.DataFrame()

        df_transposed = financials.T.reset_index()
        df_transposed.rename(columns={"index": "fiscal_date"}, inplace=True)
        df_transposed["ticker"] = ticker_symbol
        df_transposed["fiscal_date"] = pd.to_datetime(df_transposed["fiscal_date"])
        # Récupération dynamique de la devise de reporting du bilan/compte de résultat
        df_transposed["reporting_currency"] = ticker_obj.info.get("financialCurrency", "USD")

        df_transposed.columns = (
            df_transposed.columns.astype(str)
            .str.strip()
            .str.lower()
            .str.replace(" ", "_")
            .str.replace("[^a-zA-Z0-9_]", "", regex=True)
        )

        return df_transposed

    def fetch_fx_rates(self, currencies: List[str] = ["TWD", "EUR"]) -> pd.DataFrame:
        """Récupère les taux de change vers USD pour une liste de devises."""
        fallback_rates = {"TWD": 0.031, "EUR": 1.08}
        records = []

        for curr in currencies:
            pair = f"{curr}USD=X"
            logging.info(f"Récupération du taux de change : {pair}")
            hist = yf.Ticker(pair).history(period="5d")

            if hist.empty:
                logging.warning(f"Échec sur {pair}, taux de secours utilisé : {fallback_rates[curr]}")
                rate = fallback_rates[curr]
            else:
                rate = float(hist["Close"].dropna().iloc[-1])

            records.append({
                "currency": curr,
                "usd_conversion_rate": rate,
                "fetched_at": pd.Timestamp.now()
            })

        return pd.DataFrame(records)


class DuckDBIngestor:
    """Gère la connexion locale DuckDB et l'ingestion en couche brute (staging)."""

    def __init__(self, db_path: str):
        self.db_path = str(db_path)

    def ingest_dataframe(self, df: pd.DataFrame, table_name: str) -> None:
        """Insère ou remplace un DataFrame Pandas dans une table DuckDB."""
        if df.empty:
            logging.info("DataFrame vide, aucune donnée à insérer.")
            return

        with duckdb.connect(self.db_path) as conn:
            conn.register("temp_df", df)
            conn.execute(f"""
                CREATE OR REPLACE TABLE {table_name} AS 
                SELECT * FROM temp_df
            """)
            count = conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
            logging.info(f"Table '{table_name}' mise à jour. Total enregistrements : {count}")


def run_pipeline():
    """Point d'entrée du pipeline d'ingestion."""
    extractor = FinancialDataExtractor(tickers=TARGET_TICKERS)
    ingestor = DuckDBIngestor(db_path=DB_PATH)

    all_financials = []
    for symbol in TARGET_TICKERS:
        try:
            df = extractor.fetch_quarterly_financials(symbol)
            if not df.empty:
                all_financials.append(df)
        except Exception as e:
            logging.error(f"Échec de l'extraction pour {symbol} : {e}")

    if all_financials:
        combined_df = pd.concat(all_financials, ignore_index=True)
        ingestor.ingest_dataframe(combined_df, table_name="raw_quarterly_income_stmt")


# Ingestion des taux de change (TWD, EUR -> USD)
    fx_df = extractor.fetch_fx_rates(["TWD", "EUR"])
    ingestor.ingest_dataframe(fx_df, table_name="raw_fx_rates")
    logging.info("Extraction et chargement terminés avec succès dans DuckDB.")


if __name__ == "__main__":
    run_pipeline()