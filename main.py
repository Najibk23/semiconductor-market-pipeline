import argparse
import logging
import subprocess
import sys
import time
from src.extract import run_pipeline as run_extract
from src.transform import FinancialTransformer
from src.config import DB_PATH

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [ORCHESTRATOR] - %(levelname)s - %(message)s"
)


def execute_etl() -> None:
    """Exécute séquentiellement l'extraction, la normalisation FX et les transformations SQL."""
    start_time = time.perf_counter()
    logging.info("Démarrage du pipeline ETL Semiconductor Market...")

    logging.info("Étape 1/2 : Extraction Yahoo Finance & ingestion DuckDB...")
    run_extract()

    logging.info("Étape 2/2 : Modélisation SQL (Mart) & tests de qualité...")
    transformer = FinancialTransformer(db_path=DB_PATH)
    transformer.build_analytics_mart()
    transformer.run_data_quality_checks()

    elapsed = time.perf_counter() - start_time
    logging.info(f"Pipeline ETL terminé avec succès en {elapsed:.2f} secondes.")


def main():
    parser = argparse.ArgumentParser(
        description="Orchestrateur du pipeline de données financières des semi-conducteurs."
    )
    parser.add_argument(
        "--dashboard",
        action="store_true",
        help="Lance l'interface Streamlit automatiquement après l'exécution du pipeline ETL."
    )
    args = parser.parse_args()

    execute_etl()

    if args.dashboard:
        logging.info("Lancement du dashboard Streamlit...")
        subprocess.run([sys.executable, "-m", "streamlit", "run", "app.py"], check=True)


if __name__ == "__main__":
    main()