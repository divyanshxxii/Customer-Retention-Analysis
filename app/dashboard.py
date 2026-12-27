"""Customer Retention dashboard (Streamlit).

Reads the PostgreSQL star schema and the notebook outputs, so run_all.bat must have run first.

Run from the project folder:
    streamlit run app/dashboard.py
Then open http://localhost:8501
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import OUTPUTS, get_engine  # noqa: E402

st.set_page_config(page_title="Customer Retention Dashboard", page_icon="📊", layout="wide")

BLUE, LIGHT, RED, AMBER, GREY, GREEN = "#1d4ed8", "#93c5fd", "#dc2626", "#f59e0b", "#94a3b8", "#16a34a"
TIER_COLORS = {"High": RED, "Medium": AMBER, "Low": GREY}


# ------------------------------------------------------------------ data
@st.cache_resource
def engine():
    return get_engine()


@st.cache_data(ttl=600)
def q(sql: str) -> pd.DataFrame:
    return pd.read_sql(sql, engine())


@st.cache_data(ttl=600)
def csv(name: str) -> pd.DataFrame:
    path = OUTPUTS / name
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def gbp(v, short=False):
    if pd.isna(v):
        return "—"
    if short and abs(v) >= 1e6:
        return f"£{v / 1e6:.1f}M"
    if short and abs(v) >= 1e3:
        return f"£{v / 1e3:,.0f}K"
    return f"£{v:,.0f}"


try:
    headline = q("""
        WITH o AS (SELECT customer_id, COUNT(*) n FROM fact_invoice
                   WHERE customer_id IS NOT NULL AND NOT is_cancellation GROUP BY 1),
             c AS (SELECT customer_id, SUM(product_total) rev FROM fact_invoice
                   WHERE customer_id IS NOT NULL GROUP BY 1 HAVING SUM(product_total) > 0),
             r AS (SELECT *, NTILE(10) OVER (ORDER BY rev DESC) d FROM c)
        SELECT SUM(product_total) AS revenue,
               COUNT(*) FILTER (WHERE NOT is_cancellation) AS orders,
               (SELECT COUNT(*) FROM o) AS customers,
               (SELECT COUNT(*) FILTER (WHERE n >= 2) * 100.0 / COUNT(*) FROM o) AS repeat_rate,
               (SELECT SUM(rev) FILTER (WHERE d = 1) * 100 / SUM(rev) FROM r) AS top10_share,
               -SUM(product_total) FILTER (WHERE is_cancellation) * 100
                 / SUM(product_total) FILTER (WHERE NOT is_cancellation) AS return_rate
        FROM fact_invoice""").iloc[0]
except Exception as e:  # database not reachable
    st.error("Could not connect to the database. Check that PostgreSQL is running and that "
             "DATABASE_URL in .env has the right password, then refresh.")
    st.exception(e)
    st.stop()

live = q("""
    SELECT p.customer_id, p.churn_probability::float AS churn_probability, p.risk_tier,
           p.revenue_at_risk::float AS revenue_at_risk, f.days_since_last_order, f.order_count,
           GREATEST(f.total_spend, 0)::float / 4 AS value_90d,
           COALESCE(r.segment, 'Not scored') AS segment, c.primary_country AS country
    FROM churn_predictions p
    JOIN churn_features f USING (customer_id, cutoff_date)
    JOIN dim_customer c USING (customer_id)
    LEFT JOIN customer_rfm r USING (customer_id)
    WHERE p.cutoff_date = (SELECT MAX(cutoff_date) FROM churn_predictions)""")

# ------------------------------------------------------------------ header
st.title("Customer Retention and Revenue at Risk")
st.caption("UK online gift retailer · 1 Dec 2009 – 9 Dec 2011 · data from your local PostgreSQL database")

targeted = live[live.risk_tier.isin(["High", "Medium"])]
st.markdown(
    f"#### Over the next 90 days, **{gbp(live.revenue_at_risk.sum(), True)}** of expected revenue is at risk "
    f"across **{len(live):,}** active customers. A win-back offer is worth sending to **{len(targeted):,}** of them."
)

tab_overview, tab_segments, tab_cohorts, tab_churn, tab_whatif = st.tabs(
    ["📈 Overview", "👥 Segments", "🔁 Cohorts", "⚠️ Churn risk", "🧮 What-if"])

# ------------------------------------------------------------------ overview
with tab_overview:
    k = st.columns(5)
    k[0].metric("Net product revenue", gbp(headline.revenue, True), help="Product sales minus cancellations")
    k[1].metric("Orders", f"{headline.orders:,.0f}")
    k[2].metric("Repeat rate", f"{headline.repeat_rate:.1f}%", help="Customers with 2+ orders")
    k[3].metric("Top 10% of customers", f"{headline.top10_share:.1f}%", help="Share of customer revenue")
    k[4].metric("Return rate", f"{headline.return_rate:.2f}%", help="Cancelled value ÷ sales")

    monthly = q("""
        SELECT DATE_TRUNC('month', invoice_ts)::date AS month, SUM(product_total)::float AS revenue,
               COUNT(*) FILTER (WHERE NOT is_cancellation) AS orders,
               COUNT(DISTINCT customer_id) AS customers
        FROM fact_invoice GROUP BY 1 ORDER BY 1""")
    monthly["month"] = pd.to_datetime(monthly["month"])
    full = monthly[monthly.month < "2011-12-01"]
    fc = csv("revenue_forecast.csv")

    c1, c2 = st.columns([2, 1])
    with c1:
        st.subheader("Revenue peaks every Sep–Nov")
        metric = st.radio("Show", ["Revenue", "Orders", "Customers"], horizontal=True, key="m")
        col = metric.lower()
        fig = go.Figure()
        fig.add_scatter(x=full.month, y=full[col], mode="lines+markers", name="Actual",
                        line=dict(color=BLUE, width=2.5))
        if col == "revenue" and not fc.empty:
            f = fc.dropna(subset=["forecast"]).copy()
            f["month"] = pd.to_datetime(f["month"])
            last = full.iloc[-1]
            fig.add_scatter(x=[last.month, *f.month], y=[last.revenue, *f.forecast], mode="lines+markers",
                            name="Forecast (same month last year)", line=dict(color=AMBER, dash="dash", width=2.5))
        fig.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified",
                          legend=dict(orientation="h", y=1.08), yaxis_tickprefix="£" if col == "revenue" else "")
        st.plotly_chart(fig, width="stretch")
        st.caption("Dec 2011 is left out: the data stops on 9 Dec.")
    with c2:
        st.subheader("Forecast back-test")
        bt = csv("forecast_backtest.csv")
        if not bt.empty:
            bt = bt.rename(columns={bt.columns[0]: "method"})
            bt["method"] = bt["method"].replace({"naive": "Naive (last month)",
                                                 "seasonal_naive": "Same month last year",
                                                 "seasonal_naive_x_growth": "Same month last year × growth"})
            st.dataframe(bt[["method", "MAE (£)", "MAPE (%)"]].round(1), hide_index=True, width="stretch")
        st.caption("Forecast Jun–Nov 2011 from the end of May 2011. Lower error is better.")
        st.subheader("Top products")
        top = q("""
            SELECT p.description AS product, SUM(l.line_total)::float AS revenue
            FROM fact_invoice_line l JOIN dim_product p USING (stock_code)
            WHERE p.is_product GROUP BY 1 ORDER BY 2 DESC LIMIT 8""")
        top["revenue"] = top.revenue.map(gbp)
        st.dataframe(top, hide_index=True, width="stretch")

# ------------------------------------------------------------------ segments
with tab_segments:
    rfm = q("SELECT * FROM customer_rfm")
    rfm["monetary"] = rfm.monetary.astype(float)
    seg = (rfm.groupby("segment").agg(customers=("customer_id", "count"), revenue=("monetary", "sum"),
                                      avg_recency=("recency_days", "mean"), avg_orders=("frequency", "mean"))
           .sort_values("revenue", ascending=False).reset_index())
    seg["% customers"] = seg.customers / seg.customers.sum() * 100
    seg["% revenue"] = seg.revenue / seg.revenue.sum() * 100

    st.subheader("Champions bring most of the revenue")
    long = seg.melt(id_vars="segment", value_vars=["% revenue", "% customers"], var_name="share", value_name="pct")
    fig = px.bar(long, y="segment", x="pct", color="share", orientation="h", barmode="group",
                 color_discrete_map={"% revenue": BLUE, "% customers": LIGHT}, text=long.pct.round(1))
    fig.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10), yaxis=dict(categoryorder="array",
                      categoryarray=list(seg.segment[::-1])), legend_title=None, xaxis_title="%", yaxis_title=None)
    st.plotly_chart(fig, width="stretch")

    actions = csv("rfm_segment_summary.csv")
    pick = st.selectbox("Pick a segment to see its customers and action", seg.segment)
    if not actions.empty and pick in set(actions.segment):
        a = actions.set_index("segment").loc[pick]
        st.info(f"**Goal:** {a.goal}  \n**Action:** {a.action}")
    s = rfm[rfm.segment == pick].sort_values("monetary", ascending=False)
    m1, m2, m3 = st.columns(3)
    m1.metric("Customers", f"{len(s):,}")
    m2.metric("Revenue", gbp(s.monetary.sum(), True))
    m3.metric("Avg days since last order", f"{s.recency_days.mean():.0f}")
    st.dataframe(s[["customer_id", "recency_days", "frequency", "monetary", "r_score", "f_score", "m_score"]]
                 .head(200), hide_index=True, width="stretch")

# ------------------------------------------------------------------ cohorts
with tab_cohorts:
    st.subheader("About 1 in 5 new customers comes back the next month")
    coh = csv("cohort_retention.csv")
    if coh.empty:
        st.warning("outputs/cohort_retention.csv not found. Run notebook 01.")
    else:
        max_m = st.slider("Months to show", 3, 24, 12)
        hide_m0 = st.checkbox("Hide month 0 (always 100%)", value=True)
        mat = coh.pivot(index="cohort_month", columns="month_number", values="retention_pct")
        cols = [c for c in mat.columns if c <= max_m and (c > 0 or not hide_m0)]
        mat = mat[cols]
        fig = px.imshow(mat, text_auto=".0f", color_continuous_scale="Blues", aspect="auto",
                        labels=dict(x="Months since first purchase", y="First-purchase month", color="% kept"))
        fig.update_layout(height=650, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")
        st.caption("The Dec 2009 row includes customers from before the data starts. "
                   "Cells that land in Dec 2011 cover only 9 days.")

# ------------------------------------------------------------------ churn
with tab_churn:
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Model vs simple rule (test period)")
        mr = csv("churn_model_test_results.csv")
        if not mr.empty:
            mr["model"] = mr.model.replace({"baseline: days since last order > 90": "Simple rule",
                                            "logistic_regression": "Logistic regression (chosen)",
                                            "random_forest": "Random Forest", "xgboost": "XGBoost"})
            fig = px.bar(mr, x="roc_auc", y="model", orientation="h", text=mr.roc_auc.round(3),
                         color_discrete_sequence=[BLUE])
            fig.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), xaxis=dict(range=[0.5, 0.82]),
                              xaxis_title="ROC-AUC (0.5 = guessing, 1 = perfect)", yaxis_title=None)
            st.plotly_chart(fig, width="stretch")
    with c2:
        st.subheader("Season fix on the test period")
        sf = csv("seasonal_adjustment_test.csv")
        if not sf.empty:
            show = sf.copy()
            show["precision"] = (show.precision * 100).round(1).astype(str) + "%"
            show["recall"] = (show.recall * 100).round(1).astype(str) + "%"
            show["net_value"] = show.net_value.map(gbp)
            st.dataframe(show, hide_index=True, width="stretch")
            st.caption("Net value assumes a 20% win-back rate and a 15% discount.")

    st.divider()
    st.subheader("Who to call (scored 10 Dec 2011)")
    f1, f2, f3, f4 = st.columns(4)
    tiers = f1.multiselect("Risk tier", ["High", "Medium", "Low"], default=["High", "Medium"])
    segs = f2.multiselect("RFM segment", sorted(live.segment.unique()))
    countries = f3.multiselect("Country", sorted(live.country.dropna().unique()))
    min_risk = f4.number_input("Min revenue at risk (£)", min_value=0, value=0, step=50)
    view = live[live.risk_tier.isin(tiers)]
    if segs:
        view = view[view.segment.isin(segs)]
    if countries:
        view = view[view.country.isin(countries)]
    view = view[view.revenue_at_risk >= min_risk].sort_values("revenue_at_risk", ascending=False)

    m1, m2, m3 = st.columns(3)
    m1.metric("Customers in list", f"{len(view):,}")
    m2.metric("Revenue at risk", gbp(view.revenue_at_risk.sum()))
    m3.metric("Avg churn chance", f"{view.churn_probability.mean() * 100:.1f}%" if len(view) else "—")

    c1, c2 = st.columns([1, 2])
    with c1:
        t = live.groupby("risk_tier").agg(customers=("customer_id", "count"),
                                          at_risk=("revenue_at_risk", "sum")).reindex(["High", "Medium", "Low"]).reset_index()
        fig = px.bar(t, x="risk_tier", y="at_risk", color="risk_tier", color_discrete_map=TIER_COLORS,
                     text=t.at_risk.map(lambda v: gbp(v, True)), hover_data={"customers": True})
        fig.update_layout(height=340, showlegend=False, margin=dict(l=10, r=10, t=30, b=10),
                          title="Revenue at risk by tier (all customers)", xaxis_title=None, yaxis_title="£")
        st.plotly_chart(fig, width="stretch")
    with c2:
        table = view[["customer_id", "segment", "country", "risk_tier", "churn_probability",
                      "revenue_at_risk", "days_since_last_order", "order_count"]].copy()
        st.dataframe(table, hide_index=True, width="stretch", height=340,
                     column_config={
                         "churn_probability": st.column_config.ProgressColumn("Churn chance", format="%.2f",
                                                                              min_value=0, max_value=1),
                         "revenue_at_risk": st.column_config.NumberColumn("At risk (£)", format="£%.0f"),
                         "days_since_last_order": "Days since order", "order_count": "Orders (past year)"})
        st.download_button("⬇️ Download this list (CSV)", table.to_csv(index=False).encode(),
                           "win_back_call_list.csv", "text/csv")

# ------------------------------------------------------------------ what-if
with tab_whatif:
    st.subheader("Is a win-back campaign worth it?")
    st.caption("Move the sliders. These are assumptions, not results: test them with a real campaign.")
    c1, c2, c3 = st.columns(3)
    win = c1.slider("Win-back rate (churners who come back)", 0.05, 0.50, 0.20, 0.05, format="%.2f")
    disc = c2.slider("Discount on next order", 0.0, 0.30, 0.15, 0.05, format="%.2f")
    cost = c3.number_input("Contact cost per customer (£)", 0.0, 50.0, 0.0, 1.0)

    df = live.copy()
    p, v = df.churn_probability, df.value_90d
    df["expected_net"] = win * (1 - disc) * p * v - disc * (1 - p) * v - cost
    breakeven = disc / (disc + win * (1 - disc)) if (disc + win * (1 - disc)) > 0 else 0
    tiers_on = st.multiselect("Tiers to target", ["High", "Medium", "Low"], default=["High", "Medium"])
    tgt = df[df.risk_tier.isin(tiers_on)]

    protected = (win * (1 - disc) * tgt.churn_probability * tgt.value_90d).sum()
    given = (disc * (1 - tgt.churn_probability) * tgt.value_90d).sum()
    net = protected - given - cost * len(tgt)
    m = st.columns(4)
    m[0].metric("Customers contacted", f"{len(tgt):,}")
    m[1].metric("Revenue protected", gbp(protected))
    m[2].metric("Discount given away", gbp(given), help="Discount used by customers who would have stayed anyway")
    m[3].metric("Net value", gbp(net), delta="makes money" if net > 0 else "loses money",
                delta_color="normal" if net > 0 else "inverse")
    st.write(f"**Break-even churn chance:** {breakeven * 100:.0f}% — contact a customer only if their churn chance "
             f"is above this (ignoring contact cost).")

    smart = df[df.expected_net > 0]
    st.success(f"Smarter list: contact only the **{len(smart):,}** customers whose expected net value is positive "
               f"→ net value **{gbp(smart.expected_net.sum())}**.")

    rates = np.arange(0.10, 0.45, 0.05)
    discs = np.arange(0.05, 0.30, 0.05)
    grid = pd.DataFrame(
        [[(w * (1 - d) * tgt.churn_probability * tgt.value_90d - d * (1 - tgt.churn_probability) * tgt.value_90d).sum()
          - cost * len(tgt) for d in discs] for w in rates],
        index=[f"{w:.0%}" for w in rates], columns=[f"{d:.0%}" for d in discs])
    fig = px.imshow(grid, text_auto=",.0f", color_continuous_scale="RdYlGn", color_continuous_midpoint=0,
                    aspect="auto", labels=dict(x="Discount", y="Win-back rate", color="Net £"))
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=30, b=10), title="Net value (£) for the tiers you picked")
    st.plotly_chart(fig, width="stretch")
