-- =====================================================================
-- 05_rfm.sql  |  RFM scores and named segments
-- R = Recency   (days since last purchase, lower is better)
-- F = Frequency (number of orders)
-- M = Monetary  (net product revenue)
-- Each is scored 1-5 with NTILE(5); 5 = best.
-- Snapshot date = the day after the last invoice in the data (2011-12-10).
-- =====================================================================
TRUNCATE customer_rfm;

WITH base AS (
    SELECT i.customer_id,
           MAX(i.invoice_ts::DATE) FILTER (WHERE NOT i.is_cancellation)  AS last_order,
           COUNT(DISTINCT i.invoice_no) FILTER (WHERE NOT i.is_cancellation) AS frequency,
           SUM(i.product_total)                                          AS monetary
    FROM fact_invoice i
    WHERE i.customer_id IS NOT NULL
    GROUP BY i.customer_id
),
snap AS (
    SELECT (MAX(invoice_ts)::DATE + 1) AS snapshot_date FROM fact_invoice
),
scored AS (
    SELECT b.customer_id,
           s.snapshot_date,
           s.snapshot_date - b.last_order                       AS recency_days,
           b.frequency,
           b.monetary,
           NTILE(5) OVER (ORDER BY s.snapshot_date - b.last_order DESC) AS r_score,
           NTILE(5) OVER (ORDER BY b.frequency ASC)                     AS f_score,
           NTILE(5) OVER (ORDER BY b.monetary ASC)                      AS m_score
    FROM base b CROSS JOIN snap s
    WHERE b.frequency > 0 AND b.monetary > 0      -- real buyers only
)
INSERT INTO customer_rfm
SELECT customer_id, snapshot_date, recency_days, frequency, ROUND(monetary, 2),
       r_score, f_score, m_score,
       CASE
           WHEN r_score >= 4 AND (f_score + m_score) / 2.0 >= 4   THEN 'Champions'
           WHEN r_score >= 3 AND (f_score + m_score) / 2.0 >= 3   THEN 'Loyal'
           WHEN r_score >= 4                                      THEN 'Promising'
           WHEN r_score = 3                                       THEN 'Needs Attention'
           WHEN (f_score + m_score) / 2.0 >= 4.5                  THEN 'Cannot Lose Them'
           WHEN (f_score + m_score) / 2.0 >= 3                    THEN 'At Risk'
           WHEN r_score = 2                                       THEN 'Hibernating'
           ELSE 'Lost'
       END AS segment
FROM scored;

-- Segment summary (used in the README and dashboard)
SELECT segment,
       COUNT(*)                                                   AS customers,
       ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 1)          AS pct_customers,
       ROUND(SUM(monetary), 0)                                     AS revenue,
       ROUND(SUM(monetary) * 100 / SUM(SUM(monetary)) OVER (), 1)  AS pct_revenue,
       ROUND(AVG(recency_days), 0)                                 AS avg_recency_days,
       ROUND(AVG(frequency), 1)                                    AS avg_orders
FROM customer_rfm
GROUP BY segment
ORDER BY revenue DESC;
