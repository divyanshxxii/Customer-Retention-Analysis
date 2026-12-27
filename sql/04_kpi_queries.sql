-- =====================================================================
-- 04_kpi_queries.sql  |  Six business KPIs
-- Revenue in this project = product sales minus cancellations
-- (postage, fees and manual adjustments are left out: dim_product.is_product = FALSE).
-- Note: December 2011 only has data up to 9 Dec, so it is a partial month.
-- =====================================================================

-- ---------------------------------------------------------------------
-- KPI 0: headline numbers
-- ---------------------------------------------------------------------
SELECT ROUND(SUM(l.line_total) FILTER (WHERE p.is_product), 0)                       AS net_product_revenue,
       COUNT(DISTINCT i.invoice_no) FILTER (WHERE NOT i.is_cancellation)              AS orders,
       COUNT(DISTINCT i.customer_id)                                                  AS known_customers,
       ROUND(SUM(l.line_total) FILTER (WHERE p.is_product AND i.customer_id IS NULL)
             / SUM(l.line_total) FILTER (WHERE p.is_product) * 100, 1)                AS pct_revenue_no_customer_id
FROM fact_invoice_line l
JOIN fact_invoice i USING (invoice_no)
JOIN dim_product p USING (stock_code);

-- ---------------------------------------------------------------------
-- KPI 1: monthly revenue and month-on-month growth (LAG)
-- ---------------------------------------------------------------------
WITH monthly AS (
    SELECT DATE_TRUNC('month', i.invoice_ts)::DATE AS month,
           SUM(l.line_total)                        AS revenue
    FROM fact_invoice_line l
    JOIN fact_invoice i USING (invoice_no)
    JOIN dim_product p USING (stock_code)
    WHERE p.is_product
    GROUP BY 1
)
SELECT month,
       ROUND(revenue, 0)                                              AS revenue,
       ROUND(LAG(revenue) OVER (ORDER BY month), 0)                   AS prev_month_revenue,
       ROUND((revenue / LAG(revenue) OVER (ORDER BY month) - 1) * 100, 1) AS mom_growth_pct,
       ROUND((revenue / LAG(revenue, 12) OVER (ORDER BY month) - 1) * 100, 1) AS yoy_growth_pct
FROM monthly
ORDER BY month;

-- ---------------------------------------------------------------------
-- KPI 2: share of revenue from the top 10% of customers (NTILE)
-- ---------------------------------------------------------------------
WITH cust AS (
    SELECT i.customer_id, SUM(l.line_total) AS revenue
    FROM fact_invoice_line l
    JOIN fact_invoice i USING (invoice_no)
    JOIN dim_product p USING (stock_code)
    WHERE p.is_product AND i.customer_id IS NOT NULL
    GROUP BY 1
    HAVING SUM(l.line_total) > 0
),
ranked AS (
    SELECT *, NTILE(10) OVER (ORDER BY revenue DESC) AS decile FROM cust
)
SELECT decile,
       COUNT(*)                                                    AS customers,
       ROUND(SUM(revenue), 0)                                      AS revenue,
       ROUND(SUM(revenue) / SUM(SUM(revenue)) OVER () * 100, 1)    AS pct_of_customer_revenue
FROM ranked
GROUP BY decile
ORDER BY decile;

-- ---------------------------------------------------------------------
-- KPI 3: repeat rate = share of customers with 2+ orders
-- ---------------------------------------------------------------------
WITH orders AS (
    SELECT customer_id, COUNT(*) AS n_orders
    FROM fact_invoice
    WHERE customer_id IS NOT NULL AND NOT is_cancellation
    GROUP BY 1
)
SELECT COUNT(*)                                                       AS customers_with_orders,
       COUNT(*) FILTER (WHERE n_orders >= 2)                          AS repeat_customers,
       ROUND(COUNT(*) FILTER (WHERE n_orders >= 2) * 100.0 / COUNT(*), 1) AS repeat_rate_pct
FROM orders;

-- ---------------------------------------------------------------------
-- KPI 4: days between orders (LAG on each customer's distinct order dates)
-- ---------------------------------------------------------------------
WITH order_days AS (
    SELECT DISTINCT customer_id, invoice_ts::DATE AS order_date
    FROM fact_invoice
    WHERE customer_id IS NOT NULL AND NOT is_cancellation
),
gaps AS (
    SELECT customer_id,
           order_date - LAG(order_date) OVER (PARTITION BY customer_id ORDER BY order_date) AS gap_days
    FROM order_days
)
SELECT COUNT(gap_days)                                                AS gaps_measured,
       PERCENTILE_CONT(0.5)  WITHIN GROUP (ORDER BY gap_days)         AS median_gap_days,
       ROUND(AVG(gap_days), 1)                                        AS avg_gap_days,
       PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY gap_days)         AS p75_gap_days,
       PERCENTILE_CONT(0.9)  WITHIN GROUP (ORDER BY gap_days)         AS p90_gap_days
FROM gaps
WHERE gap_days IS NOT NULL;

-- ---------------------------------------------------------------------
-- KPI 5: return (cancellation) rate, by value and by order count
-- ---------------------------------------------------------------------
SELECT ROUND(-SUM(l.line_total) FILTER (WHERE i.is_cancellation)
             / SUM(l.line_total) FILTER (WHERE NOT i.is_cancellation) * 100, 2)   AS return_rate_value_pct,
       ROUND(COUNT(DISTINCT i.invoice_no) FILTER (WHERE i.is_cancellation) * 100.0
             / COUNT(DISTINCT i.invoice_no) FILTER (WHERE NOT i.is_cancellation), 2) AS cancel_invoices_per_100_orders
FROM fact_invoice_line l
JOIN fact_invoice i USING (invoice_no)
JOIN dim_product p USING (stock_code)
WHERE p.is_product;

-- ---------------------------------------------------------------------
-- KPI 6: top 10 products by net revenue
-- ---------------------------------------------------------------------
SELECT p.stock_code,
       p.description,
       SUM(l.quantity)                                             AS net_units,
       ROUND(SUM(l.line_total), 0)                                 AS net_revenue,
       COUNT(DISTINCT i.customer_id)                               AS customers
FROM fact_invoice_line l
JOIN fact_invoice i USING (invoice_no)
JOIN dim_product p USING (stock_code)
WHERE p.is_product
GROUP BY p.stock_code, p.description
ORDER BY net_revenue DESC
LIMIT 10;
