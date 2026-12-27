# ER diagram (star schema)

GitHub draws this diagram automatically. To export a picture, paste the code into https://mermaid.live.

```mermaid
erDiagram
  dim_customer ||--o{ fact_invoice : places
  dim_date ||--o{ fact_invoice : dated
  fact_invoice ||--|{ fact_invoice_line : contains
  dim_product ||--o{ fact_invoice_line : "sold as"
  dim_customer ||--o| customer_rfm : scored
  dim_customer ||--o{ churn_features : described
  churn_features ||--o| churn_predictions : predicts

  dim_customer {
    int customer_id PK
    text primary_country
    date first_purchase_date
    date last_purchase_date
  }
  dim_product {
    text stock_code PK
    text description
    bool is_product
  }
  dim_date {
    int date_key PK
    date full_date
    int year
    int quarter
    int month
    text month_name
    int week
    text day_name
    bool is_weekend
  }
  fact_invoice {
    text invoice_no PK
    int customer_id FK "nullable"
    int invoice_date FK
    timestamp invoice_ts
    text country
    bool is_cancellation
    numeric invoice_total
    numeric product_total
  }
  fact_invoice_line {
    bigint line_id PK
    text invoice_no FK
    text stock_code FK
    int quantity
    numeric unit_price
    numeric line_total
  }
  customer_rfm {
    int customer_id PK
    date snapshot_date
    int recency_days
    int frequency
    numeric monetary
    int r_score
    int f_score
    int m_score
    text segment
  }
  churn_features {
    int customer_id PK
    date cutoff_date PK
    int days_since_last_order
    int order_count
    numeric total_spend
    numeric avg_order_value
    numeric avg_gap_days
    numeric return_rate
    int distinct_products
    int tenure_days
    int orders_last_90d
    int churned
  }
  churn_predictions {
    int customer_id PK
    date cutoff_date PK
    text model_name
    numeric churn_probability
    text risk_tier
    numeric revenue_at_risk
  }
```

**Why a star schema:** one central table of events (invoices and lines) with small lookup tables around it. Queries stay short, and Power BI works best with this shape.

**Additions to the original plan:** `dim_product.is_product`, `fact_invoice.invoice_ts` and `product_total`, and three extra churn features (`tenure_days`, `orders_last_90d`). There are also two support tables: `stg_clean_lines` (cleaned staging) and `dq_log` (data-quality log).
