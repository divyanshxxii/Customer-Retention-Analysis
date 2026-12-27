-- =====================================================================
-- 03_data_quality_checks.sql  |  Sanity checks after loading. Every row should say PASS.
-- =====================================================================
SELECT 'Row count: raw - removed = final' AS check_name,
       CASE WHEN (SELECT rows_affected FROM dq_log WHERE step_no = 0)
               - (SELECT SUM(rows_affected) FROM dq_log WHERE step_no IN (1, 2, 3, 4))
               = (SELECT COUNT(*) FROM fact_invoice_line) THEN 'PASS' ELSE 'FAIL' END AS result
UNION ALL
SELECT 'Every line has an invoice',
       CASE WHEN NOT EXISTS (SELECT 1 FROM fact_invoice_line l
                             LEFT JOIN fact_invoice i USING (invoice_no)
                             WHERE i.invoice_no IS NULL) THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT 'Every line has a product',
       CASE WHEN NOT EXISTS (SELECT 1 FROM fact_invoice_line l
                             LEFT JOIN dim_product p USING (stock_code)
                             WHERE p.stock_code IS NULL) THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT 'Invoice totals = sum of lines',
       CASE WHEN ABS((SELECT SUM(invoice_total) FROM fact_invoice)
                   - (SELECT SUM(line_total) FROM fact_invoice_line)) < 1 THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT 'No invoice mixes sales and cancellations',
       CASE WHEN NOT EXISTS (SELECT 1 FROM fact_invoice_line l JOIN fact_invoice i USING (invoice_no)
                             WHERE i.is_cancellation <> (l.invoice_no LIKE 'C%')) THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT 'No prices <= 0 left',
       CASE WHEN NOT EXISTS (SELECT 1 FROM fact_invoice_line WHERE unit_price <= 0) THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT 'Sale lines have positive quantity',
       CASE WHEN NOT EXISTS (SELECT 1 FROM fact_invoice_line WHERE quantity <= 0 AND invoice_no NOT LIKE 'C%')
            THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT 'Overlap week no longer double counted',
       CASE WHEN NOT EXISTS (SELECT invoice_no FROM stg_clean_lines GROUP BY invoice_no
                             HAVING COUNT(DISTINCT source_sheet) > 1) THEN 'PASS' ELSE 'FAIL' END;
