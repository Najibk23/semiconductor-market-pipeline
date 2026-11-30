import logging
import duckdb
try:
    from src.config import DB_PATH, TARGET_TICKERS
except ImportError:
    from config import DB_PATH, TARGET_TICKERS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(message)s"
)


class FinancialTransformer:
    """Transforme les données financières brutes en métriques analytiques standardisées en USD."""

    def __init__(self, db_path: str):
        self.db_path = str(db_path)

    def build_analytics_mart(self) -> None:
        """Exécute la requête SQL de modélisation avec normalisation de devise et Window Functions."""
        query = """
        CREATE OR REPLACE TABLE mart_semiconductor_metrics AS
        WITH fx_lookup AS (
            SELECT currency, usd_conversion_rate
            FROM raw_fx_rates
        ),
        cleaned_staging AS (
            SELECT
                r.ticker,
                CAST(r.fiscal_date AS DATE) AS fiscal_date,
                COALESCE(r.reporting_currency, 'USD') AS original_currency,
                COALESCE(fx.usd_conversion_rate, 1.0) AS fx_rate_to_usd,
                r.total_revenue * COALESCE(fx.usd_conversion_rate, 1.0) AS total_revenue_usd,
                r.gross_profit * COALESCE(fx.usd_conversion_rate, 1.0) AS gross_profit_usd,
                r.operating_income * COALESCE(fx.usd_conversion_rate, 1.0) AS operating_income_usd,
                r.net_income * COALESCE(fx.usd_conversion_rate, 1.0) AS net_income_usd,
                r.research_and_development * COALESCE(fx.usd_conversion_rate, 1.0) AS rd_spend_usd
            FROM raw_quarterly_income_stmt r
            LEFT JOIN fx_lookup fx
                ON r.reporting_currency = fx.currency
            WHERE r.total_revenue IS NOT NULL
              AND r.total_revenue > 0
        ),
        enriched_metrics AS (
            SELECT
                ticker,
                fiscal_date,
                original_currency,
                ROUND(total_revenue_usd / 1e9, 2) AS revenue_billions_usd,
                ROUND(gross_profit_usd / 1e9, 2) AS gross_profit_billions_usd,
                ROUND(operating_income_usd / 1e9, 2) AS operating_income_billions_usd,
                ROUND(rd_spend_usd / 1e9, 2) AS rd_spend_billions_usd,

                -- Ratios de rentabilité et d'investissement (%)
                ROUND((gross_profit_usd / total_revenue_usd) * 100, 2) AS gross_margin_pct,
                ROUND((operating_income_usd / total_revenue_usd) * 100, 2) AS operating_margin_pct,
                ROUND((rd_spend_usd / total_revenue_usd) * 100, 2) AS rd_intensity_pct,

                -- Window Function 1 : Chiffre d'affaires du trimestre précédent (QoQ)
                LAG(total_revenue_usd) OVER (
                    PARTITION BY ticker 
                    ORDER BY fiscal_date ASC
                ) AS prev_quarter_revenue_usd,

                -- Window Function 2 : Moyenne mobile sur 4 trimestres
                ROUND(
                    AVG(total_revenue_usd / 1e9) OVER (
                        PARTITION BY ticker 
                        ORDER BY fiscal_date ASC 
                        ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
                    ), 2
                ) AS rolling_4q_revenue_billions_usd
            FROM cleaned_staging
        )
        SELECT
            ticker,
            fiscal_date,
            original_currency,
            revenue_billions_usd,
            rolling_4q_revenue_billions_usd,
            gross_profit_billions_usd,
            operating_income_billions_usd,
            rd_spend_billions_usd,
            gross_margin_pct,
            operating_margin_pct,
            rd_intensity_pct,
            ROUND(
                ((revenue_billions_usd * 1e9 - prev_quarter_revenue_usd) / prev_quarter_revenue_usd) * 100, 
                2
            ) AS qoq_revenue_growth_pct
        FROM enriched_metrics
        ORDER BY ticker ASC, fiscal_date DESC;
        """

        with duckdb.connect(self.db_path) as conn:
            conn.execute(query)
            logging.info("Table 'mart_semiconductor_metrics' générée et standardisée en USD.")

    def run_data_quality_checks(self) -> None:
        """Exécute des tests de qualité automatisés (approche dbt)."""
        with duckdb.connect(self.db_path) as conn:
            null_keys = conn.execute("""
                SELECT COUNT(*) 
                FROM mart_semiconductor_metrics 
                WHERE ticker IS NULL OR fiscal_date IS NULL
            """).fetchone()[0]

            duplicates = conn.execute("""
                SELECT COUNT(*) FROM (
                    SELECT ticker, fiscal_date, COUNT(*) 
                    FROM mart_semiconductor_metrics 
                    GROUP BY ticker, fiscal_date 
                    HAVING COUNT(*) > 1
                )
            """).fetchone()[0]

            # Test 3 : Cohérence d'échelle après normalisation USD (aucun CA trimestriel > 500 Md$)
            unscaled_anomalies = conn.execute("""
                SELECT COUNT(*) 
                FROM mart_semiconductor_metrics 
                WHERE revenue_billions_usd > 500
            """).fetchone()[0]

            if null_keys > 0 or duplicates > 0 or unscaled_anomalies > 0:
                raise ValueError(
                    f"Échec des tests qualité : {null_keys} nulls, {duplicates} doublons, {unscaled_anomalies} anomalies de devise."
                )
            
            logging.info("Tests de qualité validés (0 null, 0 doublon, 0 anomalie de devise).")


def run_transformation():
    transformer = FinancialTransformer(db_path=DB_PATH)
    transformer.build_analytics_mart()
    transformer.run_data_quality_checks()


if __name__ == "__main__":
    run_transformation()