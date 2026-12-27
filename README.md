# Customer Retention and Revenue-at-Risk Analysis (E-commerce)

Which customers matter most, who is about to stop buying, and how much revenue a win-back campaign can save. Built end to end on 2 years of real transactions from a UK online gift retailer.

**Stack:** PostgreSQL · SQL (window functions, CTEs) · Python (pandas, scikit-learn, XGBoost) · Excel what-if model · Power BI

![Executive summary preview](powerbi/preview/page1_executive_summary.png)

---

## The business problem

Getting new customers is getting more expensive, and many customers never come back. Leadership asked four questions:

1. Who are the most valuable customers, and how much revenue depends on them?
2. Which active customers are likely to stop buying in the next 90 days?
3. How much revenue is protected if we win back a share of them?
4. What should marketing do differently for each segment?

## Answers (all numbers come from the notebooks and SQL in this repo)

| Question | Answer |
|---|---|
| 1. Most valuable customers | The top **10%** of customers bring **63.2%** of customer revenue; the top 1% bring 31.2%. The RFM "Champions" segment is **22.4%** of customers and **69.7%** of revenue. |
| 2. Who will stop buying | A logistic regression ranks churners well on an unseen, later period (**ROC-AUC 0.767** vs **0.707** for a simple "days since last order" rule). On 10 Dec 2011, **3,221** of 4,264 active customers are above the contact threshold. |
| 3. Revenue protected | Expected 90-day revenue at risk is **£571,791** across all active customers, **£353,593** of it in the targeted High and Medium tiers. With a 20% win-back rate and a 15% discount (assumptions), the campaign's net value is **£34,250** (Excel model). |
| 4. What to do per segment | One action per segment, from VIP care for Champions to a personal win-back call for "Cannot Lose Them". See [notebook 02](notebooks/02_rfm.ipynb). |

## What makes this project different

- **Found a data trap most tutorials miss.** The two Excel sheets overlap: 22,523 rows (1–9 Dec 2010) appear in both. A plain load counts that week twice.
- **Churn is defined without leakage.** Features use only data before a cutoff date; the test period comes after every training label window.
- **The threshold comes from money, not from 0.5.** A discount given to a customer who would have stayed is a real cost, so the break-even churn probability is 47%.
- **Caught and fixed a seasonal failure.** The first threshold, tuned on spring data, made only £2,630 on the Sep–Dec test period. Adjusting the probabilities with last year's same-season churn rate raised that to **£12,797** (the best possible in hindsight was £12,994).
- **Every number in this README comes from the analysis.** Assumptions (win-back rate, discount) are labelled and can be changed in Excel.

---

## Data

[UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii): 1,067,371 invoice lines, 1 Dec 2009 – 9 Dec 2011, a UK-based online retailer of gifts and homewares. Many buyers are wholesalers.

| Cleaning step | Rows | Decision |
|---|---|---|
| Sheet overlap (1–9 Dec 2010 in both sheets) | 22,523 | removed second copy |
| Exact duplicate lines | 11,812 | kept one |
| Price = 0 (stock notes) | 6,014 | removed |
| Bad-debt adjustments | 6 | removed |
| Missing Customer ID | 229,201 | kept for revenue, left out of customer analysis |
| Cancellations (invoice starts with "C") | 19,104 | kept as negative revenue |
| Non-product codes (postage, fees, manual) | 5,762 | flagged, left out of revenue KPIs |
| **Clean lines** | **1,027,016** | 3.8% removed |

Full log: [docs/data_quality_log.md](docs/data_quality_log.md) · Columns: [docs/data_dictionary.md](docs/data_dictionary.md)

## Data model (star schema in PostgreSQL)

```mermaid
erDiagram
  dim_customer ||--o{ fact_invoice : places
  dim_date ||--o{ fact_invoice : dated
  fact_invoice ||--|{ fact_invoice_line : contains
  dim_product ||--o{ fact_invoice_line : "sold as"
  dim_customer ||--o| customer_rfm : scored
  dim_customer ||--o{ churn_features : described
  churn_features ||--o| churn_predictions : predicts
```

Column-level diagram: [docs/er_diagram.md](docs/er_diagram.md)

---

## Key results

### KPIs ([sql/04_kpi_queries.sql](sql/04_kpi_queries.sql))
| KPI | Value |
|---|---|
| Net product revenue | £18,927,436 |
| Orders | 40,076 |
| Customers with an order | 5,878 |
| Repeat rate (2+ orders) | 72.4% |
| Median days between orders | 31 |
| Return rate (by value) | 3.65% |
| Revenue with no Customer ID | 13.6% |
| UK share of revenue | 85.4% |
| Top product | Regency Cakestand 3 Tier (£314,045) |

### Seasonality and retention ([notebook 01](notebooks/01_eda.ipynb))
- Sep–Nov brings **36.8%** of revenue (3 of 12 months). Peak: Nov 2011, £1,427,125.
- Only about **1 in 5** new customers buys again in the next month (average month-1 retention **20.8%**, cohorts from Jan 2010).

![Cohort retention](outputs/charts/01_cohort_heatmap.png)

### Why a 90-day churn window
The median customer reorders every **31 days**, and **80.7%** of repeat purchases happen within 90 days. So 90 quiet days is a real break, not a slow month. Tested against 60 and 120 days (validation ROC-AUC 0.784 / **0.797** / 0.799): 60 is worse, and 120 is only 0.002 better while making the business wait a month longer to act.

### Churn model ([notebook 03](notebooks/03_churn_model.ipynb))
Test period: customers active on 9 Sep 2011, churn = no purchase by 8 Dec 2011 (49.6% churned).

| Model | ROC-AUC (test) | PR-AUC (test) |
|---|---|---|
| Baseline rule: days since last order | 0.707 | 0.663 |
| **Logistic regression (chosen)** | **0.767** | **0.728** |
| Random Forest | 0.765 | 0.725 |
| XGBoost | 0.764 | 0.725 |

Logistic regression was kept because the tree models were not better by more than 0.02 AUC (a rule set before looking at the test set).

With the season adjustment and the 47% break-even threshold, the model contacts 2,554 customers on the test set: **precision 66.2%** (of those contacted, how many really churned) and **recall 78.9%** (of all churners, how many we reached).

**What drives churn** (actual test churn rates, no model needed):
- Last order 0–30 days ago: 24.9% churn → 180–365 days ago: 69.5%
- 1 order in the past year: 72.1% churn → 10+ orders: 4.6%

### Revenue forecast ([notebook 04](notebooks/04_forecast.ipynb))
Back-test: forecast Jun–Nov 2011 from the end of May 2011.

| Method | MAE | MAPE |
|---|---|---|
| Naive (last month) | £233,036 | 20.1% |
| **Seasonal naive (same month last year)** | **£60,631** | **7.0%** |
| Seasonal naive × recent growth | £103,112 | 11.5% |

The seasonal method beats the naive baseline with **74% lower error**. Forecast: Dec 2011 £758,090 · Jan 2012 £578,855 · Feb 2012 £499,464.

### Win-back what-if ([excel/winback_what_if.xlsx](excel/winback_what_if.xlsx))
Change the win-back rate, discount, contact cost and which tiers to target; every number recalculates. Includes a sensitivity grid and a 4,264-row customer list with "worth contacting?" for each customer.

### Dashboard ([powerbi/](powerbi/))
4 pages: executive summary, segments, cohort retention, churn-risk list. Measures and a build guide are included; see [POWERBI_BUILD_GUIDE.md](powerbi/POWERBI_BUILD_GUIDE.md).

---

## Limitations
- **Old data, one retailer** (2009–2011, mostly UK), and many buyers are wholesalers, so behaviour differs from consumer e-commerce.
- **No A/B test.** The win-back rate and discount are assumptions. Real revenue protected must be measured with a holdout group.
- **Seasonal shift.** Churn is much lower in the Sep–Dec peak. The season adjustment relies on a single earlier year with a shorter look-back.
- **Only 2 years of history** for the forecast, so there is one back-test window and no reliable prediction intervals.
- **13.6% of revenue has no Customer ID** and cannot be included in customer analysis.

## How to run it
Full Windows setup: [docs/setup_windows.md](docs/setup_windows.md). Short version:

```bash
pip install -r requirements.txt
# put online_retail_II.xlsx in data/raw/ and set DATABASE_URL in .env
run_all.bat          # Windows   (or: bash run_all.sh)
```

## Repo map
```
sql/         01 schema · 02 clean + populate · 03 checks · 04 KPIs · 05 RFM · 06 churn features · 07 cohorts
src/         loader, SQL runner, Excel builder, Power BI export, dashboard preview
notebooks/   01 EDA · 02 RFM · 03 churn model · 04 forecast
outputs/     result tables (CSV) and charts
models/      saved churn model (joblib)
excel/       win-back what-if model
powerbi/     measures, build guide, page previews, CSV exports
docs/        business problem, data dictionary, quality log, ER diagram, interview prep, setup
```
