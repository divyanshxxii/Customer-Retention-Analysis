-- =====================================================================
-- 02_populate.sql  |  Clean the raw data and fill the star schema
-- Every cleaning rule writes a row to dq_log so the decisions are auditable.
-- =====================================================================

-- Step 0: starting point ---------------------------------------------------
INSERT INTO dq_log
SELECT 0, 'Raw rows loaded from both Excel sheets', 'none', COUNT(*),
       SUM(quantity * price), 'Starting point'
FROM raw_transactions;

-- Step 1: the two sheets overlap (1-9 Dec 2010 appears in both) -----------
DROP TABLE IF EXISTS tmp_step1;
CREATE TEMP TABLE tmp_step1 AS
SELECT r.*
FROM raw_transactions r
WHERE NOT (
    r.source_sheet = 'Year 2010-2011'
    AND r.invoice IN (SELECT DISTINCT invoice FROM raw_transactions WHERE source_sheet = 'Year 2009-2010')
);

INSERT INTO dq_log
SELECT 1, 'Sheet overlap: invoices from 1-9 Dec 2010 are in both sheets', 'removed second copy',
       (SELECT COUNT(*) FROM raw_transactions) - (SELECT COUNT(*) FROM tmp_step1),
       (SELECT SUM(quantity * price) FROM raw_transactions) - (SELECT SUM(quantity * price) FROM tmp_step1),
       'Without this, revenue for that week is counted twice';

-- Step 2: exact duplicate lines (same invoice, product, qty, price, time, customer)
DROP TABLE IF EXISTS tmp_step2;
CREATE TEMP TABLE tmp_step2 AS
SELECT *
FROM (
    SELECT t.*,
           ROW_NUMBER() OVER (
               PARTITION BY invoice, stockcode, description, quantity, invoicedate, price, customer_id, country
               ORDER BY source_sheet, source_row
           ) AS rn
    FROM tmp_step1 t
) d
WHERE rn = 1;

INSERT INTO dq_log
SELECT 2, 'Exact duplicate lines inside an invoice', 'kept one copy',
       (SELECT COUNT(*) FROM tmp_step1) - (SELECT COUNT(*) FROM tmp_step2),
       (SELECT SUM(quantity * price) FROM tmp_step1) - (SELECT SUM(quantity * price) FROM tmp_step2),
       'Assumed to be system double-scans; a real repeat purchase would normally be one line with a higher quantity';

-- Step 3: zero / negative prices and bad-debt adjustments ------------------
INSERT INTO dq_log
SELECT 3, 'Price = 0 (stock notes such as damaged, lost, found)', 'removed', COUNT(*), 0,
       'No money changed hands; almost all have no customer'
FROM tmp_step2 WHERE price = 0;

INSERT INTO dq_log
SELECT 4, 'Negative price or invoice starting with A (bad-debt adjustments)', 'removed', COUNT(*),
       SUM(quantity * price), 'Accounting entries, not customer purchases'
FROM tmp_step2 WHERE price < 0 OR invoice LIKE 'A%';

-- Step 4: build the clean staging table -----------------------------------
TRUNCATE stg_clean_lines;
INSERT INTO stg_clean_lines (source_sheet, source_row, invoice_no, stock_code, description,
                             quantity, invoice_ts, unit_price, customer_id, country, is_cancellation)
SELECT source_sheet, source_row, invoice, UPPER(stockcode), description,
       quantity, invoicedate, price, customer_id, country, invoice LIKE 'C%'
FROM tmp_step2
WHERE price > 0
  AND invoice NOT LIKE 'A%'
ORDER BY invoicedate, invoice, source_row;

INSERT INTO dq_log
SELECT 5, 'Stock codes in lower case (e.g. 85123a vs 85123A)', 'changed to upper case', COUNT(*), NULL,
       'Same product written two ways in the two sheets'
FROM stg_clean_lines s
JOIN tmp_step2 t ON t.source_sheet = s.source_sheet AND t.source_row = s.source_row
WHERE t.stockcode <> UPPER(t.stockcode);

INSERT INTO dq_log
SELECT 6, 'Missing Customer ID', 'kept for revenue, left out of customer analysis', COUNT(*),
       SUM(quantity * unit_price), 'Guest / unknown buyers cannot be tracked over time'
FROM stg_clean_lines WHERE customer_id IS NULL;

INSERT INTO dq_log
SELECT 7, 'Cancellations (invoice starts with C)', 'flagged, kept as negative revenue', COUNT(*),
       SUM(quantity * unit_price), 'Deleting them would overstate revenue'
FROM stg_clean_lines WHERE is_cancellation;

-- Dimensions --------------------------------------------------------------
INSERT INTO dim_date
SELECT TO_CHAR(d, 'YYYYMMDD')::INT, d::DATE,
       EXTRACT(YEAR FROM d), EXTRACT(QUARTER FROM d), EXTRACT(MONTH FROM d),
       TO_CHAR(d, 'FMMonth'), EXTRACT(WEEK FROM d), TO_CHAR(d, 'FMDay'),
       EXTRACT(ISODOW FROM d) IN (6, 7)
FROM GENERATE_SERIES(
        (SELECT MIN(invoice_ts)::DATE FROM stg_clean_lines),
        (SELECT MAX(invoice_ts)::DATE FROM stg_clean_lines) + 180,   -- room for forecast months
        INTERVAL '1 day') AS g(d);

-- Product: most common description per code; flag non-product codes
INSERT INTO dim_product
SELECT stock_code,
       description,
       (stock_code ~ '^[0-9]{5}' OR stock_code ~ '^DCGS' OR stock_code = 'SP1002') AS is_product
FROM (
    SELECT stock_code, description,
           ROW_NUMBER() OVER (PARTITION BY stock_code
                              ORDER BY COUNT(*) DESC, description) AS rn
    FROM stg_clean_lines
    GROUP BY stock_code, description
) x
WHERE rn = 1;

INSERT INTO dq_log
SELECT 8, 'Non-product codes (POST, DOT, M, D, BANK CHARGES, AMAZONFEE, vouchers, tests...)',
       'flagged is_product = FALSE, left out of revenue KPIs', COUNT(*), SUM(s.quantity * s.unit_price),
       'Postage, fees and manual adjustments are not product sales'
FROM stg_clean_lines s JOIN dim_product p USING (stock_code)
WHERE NOT p.is_product;

-- Customer: primary country = the country on most of their lines
INSERT INTO dim_customer
SELECT c.customer_id, c.country,
       f.first_purchase_date, f.last_purchase_date
FROM (
    SELECT customer_id, country,
           ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY COUNT(*) DESC, country) AS rn
    FROM stg_clean_lines
    WHERE customer_id IS NOT NULL
    GROUP BY customer_id, country
) c
JOIN (
    SELECT customer_id,
           (MIN(invoice_ts) FILTER (WHERE NOT is_cancellation))::DATE AS first_purchase_date,
           (MAX(invoice_ts) FILTER (WHERE NOT is_cancellation))::DATE AS last_purchase_date
    FROM stg_clean_lines
    WHERE customer_id IS NOT NULL
    GROUP BY customer_id
) f USING (customer_id)
WHERE c.rn = 1;

INSERT INTO dq_log
SELECT 9, 'Customers seen in more than one country', 'primary_country = most frequent', COUNT(*), NULL,
       'Keeps one row per customer in dim_customer'
FROM (SELECT customer_id FROM stg_clean_lines WHERE customer_id IS NOT NULL
      GROUP BY customer_id HAVING COUNT(DISTINCT country) > 1) x;

INSERT INTO dq_log
SELECT 10, 'Customers who only ever cancelled (no purchase)', 'kept in dim_customer with empty purchase dates',
       COUNT(*), NULL, 'They appear in cancellation invoices only'
FROM dim_customer WHERE first_purchase_date IS NULL;

-- Facts -------------------------------------------------------------------
INSERT INTO fact_invoice
SELECT s.invoice_no,
       MIN(s.customer_id),
       TO_CHAR(MIN(s.invoice_ts), 'YYYYMMDD')::INT,
       MIN(s.invoice_ts),
       MIN(s.country),
       BOOL_OR(s.is_cancellation),
       ROUND(SUM(s.quantity * s.unit_price), 2),
       ROUND(COALESCE(SUM(s.quantity * s.unit_price) FILTER (WHERE p.is_product), 0), 2)
FROM stg_clean_lines s
JOIN dim_product p USING (stock_code)
GROUP BY s.invoice_no;

INSERT INTO dq_log
SELECT 11, 'Invoices with more than one timestamp', 'invoice date = earliest timestamp', COUNT(*), NULL,
       'Lines of one invoice scanned across a minute boundary'
FROM (SELECT invoice_no FROM stg_clean_lines GROUP BY invoice_no
      HAVING COUNT(DISTINCT invoice_ts) > 1) x;

INSERT INTO fact_invoice_line
SELECT line_id, invoice_no, stock_code, quantity, unit_price,
       ROUND(quantity * unit_price, 2)
FROM stg_clean_lines;

INSERT INTO dq_log
SELECT 12, 'Final clean lines in fact_invoice_line', 'result', COUNT(*), SUM(line_total), 'End point'
FROM fact_invoice_line;

ANALYZE;
