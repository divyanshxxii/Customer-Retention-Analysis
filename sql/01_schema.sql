-- =====================================================================
-- 01_schema.sql  |  Star schema for the Customer Retention project
-- Run after src/load_raw.py has created raw_transactions.
-- Safe to re-run: drops and recreates every table except raw_transactions.
-- =====================================================================

DROP TABLE IF EXISTS churn_predictions, churn_features, customer_rfm,
    fact_invoice_line, fact_invoice, dim_date, dim_product, dim_customer,
    stg_clean_lines, dq_log CASCADE;

-- ---------------------------------------------------------------------
-- Data-quality log: one row per cleaning rule, with how many rows it hit
-- ---------------------------------------------------------------------
CREATE TABLE dq_log (
    step_no        INTEGER PRIMARY KEY,
    rule           TEXT    NOT NULL,
    action         TEXT    NOT NULL,
    rows_affected  INTEGER NOT NULL,
    value_affected NUMERIC(14, 2),
    reason         TEXT
);

-- ---------------------------------------------------------------------
-- Cleaned staging lines (raw_transactions is never edited)
-- ---------------------------------------------------------------------
CREATE TABLE stg_clean_lines (
    line_id        BIGSERIAL PRIMARY KEY,
    source_sheet   TEXT,
    source_row     INTEGER,
    invoice_no     TEXT        NOT NULL,
    stock_code     TEXT        NOT NULL,
    description    TEXT,
    quantity       INTEGER     NOT NULL,
    invoice_ts     TIMESTAMP   NOT NULL,
    unit_price     NUMERIC(12, 4) NOT NULL,
    customer_id    INTEGER,
    country        TEXT,
    is_cancellation BOOLEAN    NOT NULL
);

-- ---------------------------------------------------------------------
-- Dimensions
-- ---------------------------------------------------------------------
CREATE TABLE dim_customer (
    customer_id          INTEGER PRIMARY KEY,
    primary_country      TEXT,
    first_purchase_date  DATE,
    last_purchase_date   DATE
);

CREATE TABLE dim_product (
    stock_code   TEXT PRIMARY KEY,
    description  TEXT,
    is_product   BOOLEAN NOT NULL   -- FALSE for postage, fees, manual adjustments, vouchers, tests
);

CREATE TABLE dim_date (
    date_key    INTEGER PRIMARY KEY,   -- YYYYMMDD
    full_date   DATE    NOT NULL UNIQUE,
    year        SMALLINT,
    quarter     SMALLINT,
    month       SMALLINT,
    month_name  TEXT,
    week        SMALLINT,
    day_name    TEXT,
    is_weekend  BOOLEAN
);

-- ---------------------------------------------------------------------
-- Facts
-- ---------------------------------------------------------------------
CREATE TABLE fact_invoice (
    invoice_no       TEXT PRIMARY KEY,
    customer_id      INTEGER REFERENCES dim_customer (customer_id),  -- nullable: guest orders
    invoice_date     INTEGER NOT NULL REFERENCES dim_date (date_key),
    invoice_ts       TIMESTAMP NOT NULL,
    country          TEXT,
    is_cancellation  BOOLEAN NOT NULL,
    invoice_total    NUMERIC(14, 2) NOT NULL,   -- all lines, incl. postage and fees
    product_total    NUMERIC(14, 2) NOT NULL    -- product lines only (the revenue used in KPIs)
);

CREATE TABLE fact_invoice_line (
    line_id     BIGINT PRIMARY KEY,
    invoice_no  TEXT NOT NULL REFERENCES fact_invoice (invoice_no),
    stock_code  TEXT NOT NULL REFERENCES dim_product (stock_code),
    quantity    INTEGER NOT NULL,
    unit_price  NUMERIC(12, 4) NOT NULL,
    line_total  NUMERIC(14, 2) NOT NULL
);

CREATE INDEX ix_fil_invoice ON fact_invoice_line (invoice_no);
CREATE INDEX ix_fil_stock   ON fact_invoice_line (stock_code);
CREATE INDEX ix_fi_customer ON fact_invoice (customer_id);
CREATE INDEX ix_fi_date     ON fact_invoice (invoice_date);

-- ---------------------------------------------------------------------
-- Analysis tables (filled by 05_rfm.sql, 06_churn_features.sql, notebook 03)
-- ---------------------------------------------------------------------
CREATE TABLE customer_rfm (
    customer_id    INTEGER PRIMARY KEY REFERENCES dim_customer (customer_id),
    snapshot_date  DATE    NOT NULL,
    recency_days   INTEGER NOT NULL,
    frequency      INTEGER NOT NULL,
    monetary       NUMERIC(14, 2) NOT NULL,
    r_score        SMALLINT NOT NULL,
    f_score        SMALLINT NOT NULL,
    m_score        SMALLINT NOT NULL,
    segment        TEXT NOT NULL
);

CREATE TABLE churn_features (
    customer_id            INTEGER NOT NULL REFERENCES dim_customer (customer_id),
    cutoff_date            DATE    NOT NULL,
    -- All behaviour features use the 365 days BEFORE cutoff_date (same window for every cutoff)
    days_since_last_order  INTEGER NOT NULL,
    order_count            INTEGER NOT NULL,
    total_spend            NUMERIC(14, 2) NOT NULL,
    avg_order_value        NUMERIC(14, 2) NOT NULL,
    avg_gap_days           NUMERIC(10, 2),          -- NULL when the customer has only one order date
    return_rate            NUMERIC(8, 4)  NOT NULL,
    distinct_products      INTEGER NOT NULL,
    tenure_days            INTEGER NOT NULL,        -- extra: days since first order
    orders_last_90d        INTEGER NOT NULL,        -- extra: recent activity
    churned                SMALLINT,                -- NULL for the live scoring date (future unknown)
    PRIMARY KEY (customer_id, cutoff_date)
);

CREATE TABLE churn_predictions (
    customer_id        INTEGER NOT NULL,
    cutoff_date        DATE    NOT NULL,
    model_name         TEXT    NOT NULL,
    churn_probability  NUMERIC(6, 4) NOT NULL,
    risk_tier          TEXT    NOT NULL,
    revenue_at_risk    NUMERIC(14, 2) NOT NULL,
    PRIMARY KEY (customer_id, cutoff_date),
    FOREIGN KEY (customer_id, cutoff_date) REFERENCES churn_features (customer_id, cutoff_date)
);
