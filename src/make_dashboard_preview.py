"""Draw a Python preview of the 4 Power BI pages (powerbi/preview/*.png).

These are NOT Power BI screenshots. They show the intended layout with the real numbers,
so the README has pictures before the Power BI file is built. Replace them with real
screenshots once the dashboard exists.

Run:  python -m src.make_dashboard_preview
"""
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from src.config import OUTPUTS, ROOT, get_engine

OUT = ROOT / "powerbi" / "preview"
BLUE, LIGHT, RED, AMBER, GREY = "#1d4ed8", "#93c5fd", "#dc2626", "#f59e0b", "#64748b"


def kpi(ax, label, value):
    ax.axis("off")
    ax.text(0.5, 0.62, value, ha="center", va="center", fontsize=20, weight="bold", color="#0f172a")
    ax.text(0.5, 0.25, label, ha="center", va="center", fontsize=10, color=GREY)


def footer(fig):
    fig.text(0.01, 0.01, "Preview drawn in Python from the project data. Not a Power BI screenshot.",
             fontsize=8, color=GREY)


def main():
    e = get_engine()
    OUT.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")
    q = lambda s: pd.read_sql(s, e)

    # ---- Page 1: executive summary
    head = q("""SELECT SUM(product_total) rev,
                       COUNT(*) FILTER (WHERE NOT is_cancellation) orders,
                       COUNT(DISTINCT customer_id) FILTER (WHERE NOT is_cancellation) customers,
                       -SUM(product_total) FILTER (WHERE is_cancellation)
                         / SUM(product_total) FILTER (WHERE NOT is_cancellation) ret
                FROM fact_invoice""").iloc[0]
    fc = pd.read_csv(OUTPUTS / "revenue_forecast.csv", parse_dates=["month"])
    risk = pd.read_csv(OUTPUTS / "live_risk_tiers.csv")
    fig = plt.figure(figsize=(14, 7))
    gs = fig.add_gridspec(3, 4, height_ratios=[1, 2.4, 0.1])
    kpi(fig.add_subplot(gs[0, 0]), "Net product revenue (Dec 2009 - 9 Dec 2011)", f"£{head.rev/1e6:.1f}M")
    kpi(fig.add_subplot(gs[0, 1]), "Orders", f"{head.orders:,.0f}")
    kpi(fig.add_subplot(gs[0, 2]), "Customers with an order", f"{head.customers:,.0f}")
    kpi(fig.add_subplot(gs[0, 3]), "Expected 90-day revenue at risk", f"£{risk.revenue_at_risk.sum()/1e3:,.0f}K")
    ax = fig.add_subplot(gs[1, :])
    ax.plot(fc.month, fc.actual / 1e6, marker="o", color=BLUE, label="actual (full months)")
    ax.plot(fc.month, fc.forecast / 1e6, marker="o", ls="--", color=AMBER, label="forecast (seasonal naive)")
    ax.set_title("Monthly net product revenue (£M)"); ax.legend()
    fig.suptitle("Page 1 · Executive summary", x=0.01, ha="left", fontsize=14, weight="bold")
    footer(fig); fig.tight_layout(rect=(0, 0.02, 1, 0.96))
    fig.savefig(OUT / "page1_executive_summary.png", dpi=110); plt.close(fig)

    # ---- Page 2: segments
    seg = pd.read_csv(OUTPUTS / "rfm_segment_summary.csv")
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    s = seg.sort_values("revenue")
    y = range(len(s))
    axes[0].barh([i + 0.2 for i in y], s.pct_revenue, height=0.4, color=BLUE, label="% of revenue")
    axes[0].barh([i - 0.2 for i in y], s.pct_customers, height=0.4, color=LIGHT, label="% of customers")
    axes[0].set_yticks(list(y)); axes[0].set_yticklabels(s.segment)
    axes[0].set_title("Share of revenue vs share of customers"); axes[0].legend()
    axes[1].axis("off")
    tbl = seg[["segment", "customers", "goal"]].values.tolist()
    t = axes[1].table(cellText=tbl, colLabels=["Segment", "Customers", "Goal"], loc="center", cellLoc="left",
                      colWidths=[0.28, 0.17, 0.55])
    t.auto_set_font_size(False); t.set_fontsize(9); t.scale(1, 1.6)
    axes[1].set_title("Action per segment")
    fig.suptitle("Page 2 · Customer segments (RFM)", x=0.01, ha="left", fontsize=14, weight="bold")
    footer(fig); fig.tight_layout(rect=(0, 0.02, 1, 0.95))
    fig.savefig(OUT / "page2_segments.png", dpi=110); plt.close(fig)

    # ---- Page 3: cohort retention
    coh = pd.read_csv(OUTPUTS / "cohort_retention.csv")
    mat = coh.pivot(index="cohort_month", columns="month_number", values="retention_pct").iloc[:, :13]
    fig, ax = plt.subplots(figsize=(14, 7.5))
    ax.grid(False)
    sns.heatmap(mat, annot=True, fmt=".0f", cmap="Blues", ax=ax, cbar_kws={"label": "% retained"})
    ax.set_xlabel("Months since first purchase"); ax.set_ylabel("First-purchase month")
    fig.suptitle("Page 3 · Cohort retention", x=0.01, ha="left", fontsize=14, weight="bold")
    footer(fig); fig.tight_layout(rect=(0, 0.02, 1, 0.95))
    fig.savefig(OUT / "page3_cohort_retention.png", dpi=110); plt.close(fig)

    # ---- Page 4: churn risk
    lst = pd.read_csv(OUTPUTS / "churn_risk_list.csv")
    fig, axes = plt.subplots(1, 2, figsize=(14, 6), gridspec_kw={"width_ratios": [1, 1.4]})
    order = ["High", "Medium", "Low"]
    r = risk.set_index("risk_tier").reindex(order)
    axes[0].bar(order, r.revenue_at_risk / 1e3, color=[RED, AMBER, LIGHT])
    for i, (c, v) in enumerate(zip(r.customers, r.revenue_at_risk)):
        axes[0].text(i, v / 1e3, f"{c:,} customers", ha="center", va="bottom", fontsize=9)
    axes[0].set_title("Expected 90-day revenue at risk by tier (£K)")
    axes[1].axis("off")
    top = lst.head(12)[["customer_id", "segment", "churn_probability", "risk_tier", "revenue_at_risk"]].copy()
    top["churn_probability"] = (top.churn_probability * 100).round(0).astype(int).astype(str) + "%"
    top["revenue_at_risk"] = top.revenue_at_risk.map(lambda v: f"£{v:,.0f}")
    t = axes[1].table(cellText=top.values.tolist(),
                      colLabels=["Customer", "RFM segment", "Churn prob.", "Tier", "Revenue at risk"],
                      loc="center", cellLoc="left")
    t.auto_set_font_size(False); t.set_fontsize(9); t.scale(1, 1.5)
    axes[1].set_title("Who to call first (sorted by revenue at risk)")
    fig.suptitle("Page 4 · Churn risk and win-back list (scored 10 Dec 2011)", x=0.01, ha="left",
                 fontsize=14, weight="bold")
    footer(fig); fig.tight_layout(rect=(0, 0.02, 1, 0.95))
    fig.savefig(OUT / "page4_churn_risk.png", dpi=110); plt.close(fig)
    print(f"Saved previews to {OUT}")


if __name__ == "__main__":
    main()
