# Data dictionary

## Source file: `online_retail_II.xlsx` (2 sheets)

| Column | Meaning |
|---|---|
| Invoice | 6-digit invoice number. Starts with **C** = cancellation, **A** = bad-debt adjustment |
| StockCode | 5-digit product code, sometimes with a letter for a variant. Non-product codes: POST, DOT, M, D, BANK CHARGES… |
| Description | Product name |
| Quantity | Units per line. Negative on cancellations |
| InvoiceDate | Date and time of the invoice |
| Price | Unit price in £ |
| Customer ID | 5-digit customer number. Blank for about 23% of raw rows (243,007 of 1,067,371) |
| Country | Customer's country |

## Tables in PostgreSQL

### raw_transactions (staging, never edited)
Every column above (lower-case names: `invoice, stockcode, description, quantity, invoicedate, price, customer_id, country`) plus `source_sheet` and `source_row` (Excel row number), so any row can be traced back to the file.

### stg_clean_lines
Raw rows after cleaning rules 1–5 (see data_quality_log.md). Feeds the facts.

### dim_customer: one row per customer
| Column | Meaning |
|---|---|
| customer_id (PK) | Customer number |
| primary_country | Country on most of their lines |
| first_purchase_date | First non-cancelled invoice date |
| last_purchase_date | Last non-cancelled invoice date |

### dim_product: one row per stock code
| Column | Meaning |
|---|---|
| stock_code (PK) | Upper-case code |
| description | Most common description for the code |
| is_product | FALSE for postage, fees, manual adjustments, vouchers, tests |

### dim_date: one row per day (Dec 2009 – Jun 2012)
`date_key` (PK, YYYYMMDD), `full_date`, `year`, `quarter`, `month`, `month_name`, `week`, `day_name`, `is_weekend`

### fact_invoice: one row per invoice
| Column | Meaning |
|---|---|
| invoice_no (PK) | Invoice number |
| customer_id (FK, nullable) | Blank = guest order |
| invoice_date (FK) | `dim_date.date_key` |
| invoice_ts | Full timestamp (earliest if several) |
| country | Invoice country |
| is_cancellation | TRUE if the invoice starts with C |
| invoice_total | Sum of all lines, including postage and fees |
| product_total | Sum of product lines only: **the revenue used in all KPIs** |

### fact_invoice_line: one row per invoice line
`line_id` (PK), `invoice_no` (FK), `stock_code` (FK), `quantity`, `unit_price`, `line_total` (= quantity × unit_price)

### customer_rfm: one row per customer with positive revenue (snapshot 10 Dec 2011)
| Column | Meaning |
|---|---|
| recency_days | Days from last order to snapshot |
| frequency | Number of orders |
| monetary | Net product revenue (£) |
| r_score, f_score, m_score | 1–5 from `NTILE(5)`; 5 = best |
| segment | Champions, Loyal, Promising, Needs Attention, Cannot Lose Them, At Risk, Hibernating, Lost |

### churn_features: one row per (customer, cutoff_date)
Population: customers with at least one order in the 365 days before the cutoff. All features use those 365 days only.

| Column | Meaning |
|---|---|
| cutoff_date (PK part) | 2010-12-09, 2011-03-09, 2011-06-09 (train), 2011-09-09 (test), 2011-12-10 (live) |
| days_since_last_order | Days from last order to cutoff |
| order_count | Orders in the 365 days |
| total_spend | Net product revenue in the 365 days |
| avg_order_value | Gross spend ÷ orders |
| avg_gap_days | Average days between order dates (empty if only one order date) |
| return_rate | Cancelled value ÷ gross spend |
| distinct_products | Different products bought |
| tenure_days | Days since the customer's first ever order (extra) |
| orders_last_90d | Orders in the 90 days before the cutoff (extra) |
| churned | 1 = no order in the 90 days after the cutoff; empty for the live date |

### churn_predictions: one row per (customer, cutoff_date)
| Column | Meaning |
|---|---|
| model_name | Model and version used |
| churn_probability | Season-adjusted probability of no order in the next 90 days |
| risk_tier | High (≥ 70%), Medium (≥ 47% break-even), Low |
| revenue_at_risk | churn_probability × (total_spend ÷ 4): expected 90-day revenue lost |

### dq_log
One row per cleaning rule: `step_no, rule, action, rows_affected, value_affected, reason`.
