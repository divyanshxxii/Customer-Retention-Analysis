-- =====================================================================
-- 07_cohort_retention.sql  |  Monthly cohort retention
-- Cohort = the month of a customer's first purchase.
-- Retention in month N = share of the cohort that bought again N months later.
-- Caveat: the Dec 2009 cohort includes customers who already existed before
-- the data starts, so it looks unusually loyal.
-- =====================================================================
WITH purchases AS (
    SELECT DISTINCT customer_id, DATE_TRUNC('month', invoice_ts)::DATE AS order_month
    FROM fact_invoice
    WHERE customer_id IS NOT NULL AND NOT is_cancellation
),
first_month AS (
    SELECT customer_id, MIN(order_month) AS cohort_month
    FROM purchases
    GROUP BY customer_id
),
activity AS (
    SELECT f.cohort_month,
           (EXTRACT(YEAR FROM p.order_month) - EXTRACT(YEAR FROM f.cohort_month)) * 12
         + (EXTRACT(MONTH FROM p.order_month) - EXTRACT(MONTH FROM f.cohort_month)) AS month_number,
           p.customer_id
    FROM purchases p
    JOIN first_month f USING (customer_id)
),
cohort_size AS (
    SELECT cohort_month, COUNT(*) AS customers FROM first_month GROUP BY 1
)
SELECT a.cohort_month,
       s.customers                                       AS cohort_size,
       a.month_number::INT                               AS month_number,
       COUNT(DISTINCT a.customer_id)                     AS active_customers,
       ROUND(COUNT(DISTINCT a.customer_id) * 100.0 / s.customers, 1) AS retention_pct
FROM activity a
JOIN cohort_size s USING (cohort_month)
GROUP BY a.cohort_month, s.customers, a.month_number
ORDER BY a.cohort_month, a.month_number;
