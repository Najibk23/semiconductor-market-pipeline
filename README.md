# 🔬 Semiconductor Market Financial & R&D Pipeline

Pipeline ETL de bout en bout conçu pour extraire, normaliser, modéliser et visualiser les performances financières et l'effort de R&D des leaders mondiaux de la chaîne de valeur des semi-conducteurs (**Nvidia, TSMC, ASML, AMD, Intel**).

---

## 🏗️ Architecture du Pipeline

```text
┌──────────────────────┐      ┌───────────────────────────────┐      ┌──────────────────────────────┐
│   Yahoo Finance API  │      │         DuckDB (OLAP)         │      │     Streamlit & Plotly       │
│                      │      │                               │      │                              │
│ • Income Statements  │─────▶│ 1. Raw Layer                  │      │ • KPIs trimestriels (USD)    │
│   (NVDA, TSM, ASML,  │      │    - raw_quarterly_income_stmt│      │ • Croissance QoQ & Moy. 4T   │
│    AMD, INTC)        │      │    - raw_fx_rates (TWD, EUR)  │      │ • Marge Brute vs Effort R&D  │
│ • Taux de change FX  │      │                               │      │ • Rafraîchissement ETL live  │
│   (TWDUSD=X, EURUSD) │      │ 2. Analytics Mart             │─────▶│                              │
└──────────────────────┘      │    - mart_semiconductor_metrics│     └──────────────────────────────┘
                              │      (SQL Window Functions)   │
                              │                               │
                              │ 3. Data Quality Gate          │
                              │    - Nulls, Doublons, Échelle │
                              └───────────────────────────────┘
                                              ▲
                                              │ Orchestration
                                        ┌─────┴─────┐
                                        │  main.py  │
                                        └───────────┘


 Choix Techniques & Problématiques Résolues
Normalisation Multi-Devises Dynamique (FX) : TSMC publiant ses états financiers en TWD (dollar taïwanais) et ASML en EUR (euro), le pipeline extrait les taux de change spot (TWDUSD=X, EURUSD=X) avec mécanisme de fallback et convertit dynamiquement tous les montants en milliards de USD dans la couche Mart.

Modélisation Analytique SQL sous DuckDB :

Utilisation de CTEs modulaires pour le nettoyage, la jointure FX et le calcul des ratios financiers (gross_margin_pct, operating_margin_pct, rd_intensity_pct).

Calcul de la croissance trimestrielle (QoQ) et de la moyenne mobile sur 4 trimestres via des Window Functions SQL (LAG(), AVG() OVER (PARTITION BY ticker ORDER BY fiscal_date ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)).

Tests de Qualité Automatisés (Data Quality Gate) : Validation systématique après chaque transformation (absence de valeurs nulles critiques, unicité de la clé composite (ticker, fiscal_date), cohérence d'échelle post-conversion FX).

Orchestration & Visualisation Interactive : Exécution unifiée via main.py et interface interactive Streamlit permettant de déclencher une mise à jour ETL en direct.

semiconductor-market-pipeline/
├── data/
│   └── raw/                    # Base analytique locale DuckDB (ignorée par Git)
├── src/
│   ├── __init__.py
│   ├── config.py               # Paramètres globaux, tickers cibles et chemins
│   ├── extract.py              # Ingestion Yahoo Finance (états financiers + taux FX)
│   └── transform.py            # Modélisation SQL Mart (DuckDB) & tests qualité
├── app.py                      # Dashboard interactif Streamlit & Plotly
├── main.py                     # Orchestrateur CLI du pipeline complet
├── requirements.txt            # Dépendances Python
├── .gitignore                  # Exclusion de .venv, __pycache__ et fichiers .duckdb
└── README.md