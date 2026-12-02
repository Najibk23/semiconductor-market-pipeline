import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st
from main import execute_etl
from src.config import DB_PATH


st.set_page_config(
    page_title="Semiconductor Market Intelligence",
    page_icon="🔬",
    layout="wide"
)

COMPANY_NAMES = {
    "NVDA": "Nvidia",
    "TSM": "TSMC",
    "ASML": "ASML",
    "AMD": "AMD",
    "INTC": "Intel"
}


@st.cache_data(ttl=300)
def load_mart_data() -> pd.DataFrame:
    """Charge la table analytique standardisée en USD depuis DuckDB."""
    with duckdb.connect(str(DB_PATH), read_only=True) as conn:
        df = conn.execute("""
            SELECT *
            FROM mart_semiconductor_metrics
            ORDER BY fiscal_date ASC, ticker ASC
        """).df()
    df["company"] = df["ticker"].map(COMPANY_NAMES).fillna(df["ticker"])
    df["fiscal_date"] = pd.to_datetime(df["fiscal_date"])
    return df


@st.cache_data(ttl=300)
def load_fx_rates() -> pd.DataFrame:
    """Charge les taux de change utilisés lors de la dernière ingestion."""
    with duckdb.connect(str(DB_PATH), read_only=True) as conn:
        return conn.execute("SELECT * FROM raw_fx_rates ORDER BY currency ASC").df()

def ensure_database_ready() -> None:
    """Exécute le pipeline ETL initial si la base DuckDB n'existe pas encore (ex: Streamlit Cloud)."""
    if not DB_PATH.exists():
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with st.spinner("Initialisation de la base de données analytique (première exécution)..."):
            execute_etl()

def main():
    st.title("🔬 Semiconductor Financial & R&D Intelligence")
    st.caption("Pipeline ETL automatisé : Extraction Yahoo Finance • Normalisation FX dynamique...")
    ensure_database_ready()
    df = load_mart_data()
    fx_df = load_fx_rates()

    # Barre latérale : filtres et options d'affichage
    st.sidebar.header("Paramètres d'analyse")
    all_tickers = sorted(df["ticker"].unique().tolist())
    selected_tickers = st.sidebar.multiselect(
        "Entreprises sélectionnées",
        options=all_tickers,
        default=all_tickers
    )

    revenue_metric = st.sidebar.radio(
        "Métrique de chiffre d'affaires",
        options=["Trimestriel brut", "Moyenne mobile 4 trimestres (Window SQL)"],
        index=0
    )

    st.sidebar.divider()
    if st.sidebar.button("🔄 Actualiser les données (ETL)", use_container_width=True):
        with st.spinner("Extraction Yahoo Finance, FX et recalcul SQL en cours..."):
             execute_etl()
             st.cache_data.clear()
        st.success("Base DuckDB mise à jour !")
        st.rerun()
 
    if not selected_tickers:
        st.warning("Sélectionnez au moins un ticker dans la barre latérale.")
        return

    filtered_df = df[df["ticker"].isin(selected_tickers)].copy()

    # Dernier trimestre disponible par entreprise
    latest_df = (
        filtered_df.sort_values("fiscal_date")
        .groupby("ticker", as_index=False)
        .last()
        .sort_values("revenue_billions_usd", ascending=False)
    )

    # Section KPIs enrichis
    st.subheader("Dernier trimestre publié (Standardisé en USD)")
    cols = st.columns(len(latest_df))
    for col, (_, row) in zip(cols, latest_df.iterrows()):
        qoq_val = f"{row['qoq_revenue_growth_pct']:+.2f}% QoQ" if pd.notna(row["qoq_revenue_growth_pct"]) else "N/A"
        col.metric(
            label=f"{row['company']} ({row['ticker']})",
            value=f"${row['revenue_billions_usd']:.2f} Md",
            delta=qoq_val
        )
        col.caption(f"Marge brute : **{row['gross_margin_pct']:.1f}%** | R&D : **{row['rd_intensity_pct']:.1f}%**")

    st.divider()

    # Organisation en 3 onglets analytiques
    tab1, tab2, tab3 = st.tabs([
        "📈 Croissance & Revenus",
        "⚖️ Rentabilité & Effort R&D",
        "🗄️ Mart SQL & Traçabilité FX"
    ])

    with tab1:
        y_col = "revenue_billions_usd" if revenue_metric == "Trimestriel brut" else "rolling_4q_revenue_billions_usd"
        y_label = "CA Trimestriel (Md USD)" if revenue_metric == "Trimestriel brut" else "CA Moyen Glissant 4T (Md USD)"

        fig_rev = px.line(
            filtered_df,
            x="fiscal_date",
            y=y_col,
            color="ticker",
            markers=True,
            title=f"Évolution comparée : {revenue_metric}",
            labels={
                "fiscal_date": "Trimestre fiscal",
                y_col: y_label,
                "ticker": "Entreprise"
            }
        )
        fig_rev.update_layout(hovermode="x unified", yaxis_title=y_label)
        st.plotly_chart(fig_rev, use_container_width=True)

    with tab2:
        col_left, col_right = st.columns(2)

        with col_left:
            fig_scatter = px.scatter(
                latest_df,
                x="rd_intensity_pct",
                y="gross_margin_pct",
                size="revenue_billions_usd",
                color="ticker",
                text="ticker",
                size_max=55,
                title="Marge Brute (%) vs Intensité R&D (%)",
                labels={
                    "rd_intensity_pct": "Intensité R&D (% du CA)",
                    "gross_margin_pct": "Marge Brute (%)",
                    "revenue_billions_usd": "CA Trimestriel (Md USD)"
                }
            )
            fig_scatter.update_traces(textposition="top center")
            st.plotly_chart(fig_scatter, use_container_width=True)

        with col_right:
            margins_melted = latest_df.melt(
                id_vars=["ticker", "company"],
                value_vars=["gross_margin_pct", "operating_margin_pct", "rd_intensity_pct"],
                var_name="Indicateur",
                value_name="Pourcentage"
            )
            label_map = {
                "gross_margin_pct": "Marge Brute (%)",
                "operating_margin_pct": "Marge Opérationnelle (%)",
                "rd_intensity_pct": "Effort R&D (% CA)"
            }
            margins_melted["Indicateur"] = margins_melted["Indicateur"].map(label_map)

            fig_bar = px.bar(
                margins_melted,
                x="ticker",
                y="Pourcentage",
                color="Indicateur",
                barmode="group",
                title="Structure des marges et investissement R&D",
                labels={"ticker": "Entreprise", "Pourcentage": "% du Chiffre d'Affaires"}
            )
            st.plotly_chart(fig_bar, use_container_width=True)

    with tab3:
        st.markdown("#### Taux de change appliqués lors de la normalisation (`raw_fx_rates`)")
        st.dataframe(fx_df, use_container_width=True, hide_index=True)

        st.markdown("#### Table analytique complète (`mart_semiconductor_metrics`)")
        st.dataframe(
            filtered_df.sort_values(["fiscal_date", "ticker"], ascending=[False, True]),
            use_container_width=True,
            hide_index=True
        )


if __name__ == "__main__":
    main()