-- =====================================================================
-- 06_churn_features.sql  |  One row per (customer, cutoff date)
--
-- Churn definition
--   * Population: customers who bought at least once in the 365 days BEFORE the cutoff
--   * Features:   built only from data BEFORE the cutoff (no leakage)
--   * Label:      churned = 1 if NO purchase in the 90 days AFTER the cutoff
--
-- Cutoffs (time-based design)
--   2010-12-09, 2011-03-09, 2011-06-09  -> training   (labels end before 2011-09-09)
--   2011-09-09                          -> test       (label window ends 2011-12-08)
--   2011-12-10                          -> live scoring: future unknown, churned = NULL
-- The window length is a parameter here so 60 and 120 days can be tested too
-- (see notebook 03); the table stores the 90-day label.
-- =====================================================================
TRUNCATE churn_predictions, churn_features;

WITH cutoffs(cutoff_date, has_label) AS (
    VALUES (DATE '2010-12-09', TRUE),
           (DATE '2011-03-09', TRUE),
           (DATE '2011-06-09', TRUE),
           (DATE '2011-09-09', TRUE),
           (DATE '2011-12-10', FALSE)
),
-- product value per invoice, split into sales and cancellations
inv AS (
    SELECT invoice_no, customer_id, invoice_ts, is_cancellation, product_total
    FROM fact_invoice
    WHERE customer_id IS NOT NULL
),
hist AS (   -- everything in the 365 days before each cutoff
    SELECT c.cutoff_date, i.*
    FROM cutoffs c
    JOIN inv i
      ON i.invoice_ts <  c.cutoff_date
     AND i.invoice_ts >= c.cutoff_date - INTERVAL '365 days'
),
order_dates AS (
    SELECT DISTINCT cutoff_date, customer_id, invoice_ts::DATE AS d
    FROM hist WHERE NOT is_cancellation
),
gaps AS (
    SELECT cutoff_date, customer_id,
           CASE WHEN COUNT(*) > 1
                THEN (MAX(d) - MIN(d))::NUMERIC / (COUNT(*) - 1) END AS avg_gap_days
    FROM order_dates
    GROUP BY cutoff_date, customer_id
),
products AS (
    SELECT h.cutoff_date, h.customer_id, COUNT(DISTINCT l.stock_code) AS distinct_products
    FROM hist h
    JOIN fact_invoice_line l ON l.invoice_no = h.invoice_no
    JOIN dim_product p ON p.stock_code = l.stock_code AND p.is_product
    WHERE NOT h.is_cancellation
    GROUP BY h.cutoff_date, h.customer_id
),
agg AS (
    SELECT cutoff_date, customer_id,
           cutoff_date - MAX(invoice_ts::DATE) FILTER (WHERE NOT is_cancellation)     AS days_since_last_order,
           COUNT(*) FILTER (WHERE NOT is_cancellation)                                 AS order_count,
           SUM(product_total)                                                          AS total_spend,
           SUM(product_total) FILTER (WHERE NOT is_cancellation)                       AS gross_spend,
           -COALESCE(SUM(product_total) FILTER (WHERE is_cancellation), 0)             AS returned_value,
           COUNT(*) FILTER (WHERE NOT is_cancellation
                            AND invoice_ts >= cutoff_date - INTERVAL '90 days')        AS orders_last_90d
    FROM hist
    GROUP BY cutoff_date, customer_id
    HAVING COUNT(*) FILTER (WHERE NOT is_cancellation) > 0      -- must have bought before cutoff
),
future AS (  -- did they buy in the 90 days after the cutoff?
    SELECT DISTINCT c.cutoff_date, i.customer_id
    FROM cutoffs c
    JOIN inv i
      ON NOT i.is_cancellation
     AND i.invoice_ts >= c.cutoff_date
     AND i.invoice_ts <  c.cutoff_date + INTERVAL '90 days'
    WHERE c.has_label
)
INSERT INTO churn_features
SELECT a.customer_id,
       a.cutoff_date,
       a.days_since_last_order,
       a.order_count,
       ROUND(a.total_spend, 2),
       ROUND(a.gross_spend / a.order_count, 2)                         AS avg_order_value,
       ROUND(g.avg_gap_days, 2),
       ROUND(CASE WHEN a.gross_spend > 0
                  THEN LEAST(a.returned_value / a.gross_spend, 1) ELSE 0 END, 4) AS return_rate,
       COALESCE(p.distinct_products, 0),
       a.cutoff_date - dc.first_purchase_date                          AS tenure_days,
       a.orders_last_90d,
       CASE WHEN NOT c.has_label THEN NULL
            WHEN f.customer_id IS NULL THEN 1 ELSE 0 END               AS churned
FROM agg a
JOIN cutoffs c USING (cutoff_date)
JOIN dim_customer dc USING (customer_id)
LEFT JOIN gaps g      USING (cutoff_date, customer_id)
LEFT JOIN products p  USING (cutoff_date, customer_id)
LEFT JOIN future f    USING (cutoff_date, customer_id);

-- Check: rows and churn rate per cutoff
SELECT cutoff_date,
       COUNT(*)                                   AS customers,
       SUM(churned)                               AS churned,
       ROUND(AVG(churned) * 100, 1)               AS churn_rate_pct
FROM churn_features
GROUP BY cutoff_date
ORDER BY cutoff_date;
