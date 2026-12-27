"""Export the tables Power BI needs as CSV files (powerbi/exports/).

Two ways to feed Power BI:
  1. Recommended: connect Power BI Desktop straight to PostgreSQL (Get data > PostgreSQL database).
  2. Fallback: load these CSV files (Get data > Text/CSV).

Run:  python -m src.export_powerbi            (all tables, ~45 MB because of the line table)
      python -m src.export_powerbi --small    (skip fact_invoice_line)
"""
import sys

import pandas as pd

from src.config import POWERBI, get_engine

QUERIES = {
    "dim_customer": """
        SELECT c.*, COALESCE(r.segment, 'Not scored') AS rfm_segment,
               r.r_score, r.f_score, r.m_score, r.recency_days, r.frequency, r.monetary
        FROM dim_customer c LEFT JOIN customer_rfm r USING (customer_id)""",
    "dim_product": "SELECT * FROM dim_product",
    "dim_date": "SELECT * FROM dim_date",
    "fact_invoice": "SELECT * FROM fact_invoice",
    "fact_invoice_line": "SELECT * FROM fact_invoice_line",
    "churn_predictions_live": """
        SELECT p.customer_id, p.cutoff_date, p.model_name, p.churn_probability, p.risk_tier,
               p.revenue_at_risk, f.days_since_last_order, f.order_count, f.total_spend,
               COALESCE(r.segment, 'Not scored') AS rfm_segment, c.primary_country
        FROM churn_predictions p
        JOIN churn_features f USING (customer_id, cutoff_date)
        JOIN dim_customer c USING (customer_id)
        LEFT JOIN customer_rfm r USING (customer_id)
        WHERE p.cutoff_date = (SELECT MAX(cutoff_date) FROM churn_predictions)""",
}

# Small tables produced by the notebooks (already in outputs/) are copied as-is
FROM_OUTPUTS = ["cohort_retention.csv", "revenue_forecast.csv", "rfm_segment_summary.csv",
                "live_risk_tiers.csv", "churn_model_test_results.csv"]


def main(small: bool) -> None:
    POWERBI.mkdir(parents=True, exist_ok=True)
    engine = get_engine()
    for name, sql in QUERIES.items():
        if small and name == "fact_invoice_line":
            continue
        df = pd.read_sql(sql, engine)
        df.to_csv(POWERBI / f"{name}.csv", index=False)
        print(f"{name}.csv  {len(df):,} rows")
    outputs = POWERBI.parents[1] / "outputs"
    for f in FROM_OUTPUTS:
        src = outputs / f
        if src.exists():
            (POWERBI / f).write_bytes(src.read_bytes())
            print(f"{f}  copied from outputs/")


if __name__ == "__main__":
    main(small="--small" in sys.argv)
