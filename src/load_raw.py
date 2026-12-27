"""Step 1: load the raw Excel file into PostgreSQL table raw_transactions, untouched.

The file has two sheets (2009-2010 and 2010-2011). We load both and record which
sheet and row each line came from, so every later cleaning decision can be traced.

Run:  python -m src.load_raw
"""
import io
import time

import pandas as pd
from sqlalchemy import text

from src.config import RAW_FILE, get_engine

RENAME = {
    "Invoice": "invoice",
    "StockCode": "stockcode",
    "Description": "description",
    "Quantity": "quantity",
    "InvoiceDate": "invoicedate",
    "Price": "price",
    "Customer ID": "customer_id",
    "Country": "country",
}

DDL = """
DROP TABLE IF EXISTS raw_transactions CASCADE;
CREATE TABLE raw_transactions (
    source_sheet  TEXT      NOT NULL,
    source_row    INTEGER   NOT NULL,
    invoice       TEXT,
    stockcode     TEXT,
    description   TEXT,
    quantity      INTEGER,
    invoicedate   TIMESTAMP,
    price         NUMERIC(12, 4),
    customer_id   INTEGER,
    country       TEXT,
    PRIMARY KEY (source_sheet, source_row)
);
"""


def read_excel() -> pd.DataFrame:
    if not RAW_FILE.exists():
        raise FileNotFoundError(
            f"Put online_retail_II.xlsx in {RAW_FILE.parent} (see docs/setup_windows.md)"
        )
    t = time.time()
    sheets = pd.read_excel(RAW_FILE, sheet_name=None, dtype={"Invoice": str, "StockCode": str})
    print(f"Read {len(sheets)} sheets in {time.time() - t:.0f}s")
    parts = []
    for name, df in sheets.items():
        df = df.rename(columns=RENAME)
        df.insert(0, "source_row", range(2, len(df) + 2))  # Excel row number (row 1 = header)
        df.insert(0, "source_sheet", name)
        parts.append(df)
    df = pd.concat(parts, ignore_index=True)
    # Gotcha: pandas reads Customer ID as a decimal (13085.0) because of blanks -> nullable int
    df["customer_id"] = df["customer_id"].astype("Int64")
    for col in ["invoice", "stockcode", "description", "country"]:
        df[col] = df[col].astype("string").str.strip()
    return df


def copy_to_postgres(df: pd.DataFrame) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text(DDL))
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=False, na_rep="\\N")
    buf.seek(0)
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            cur.copy_expert(
                "COPY raw_transactions FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf
            )
        raw.commit()
    finally:
        raw.close()
    with engine.connect() as conn:
        n = conn.execute(text("SELECT COUNT(*) FROM raw_transactions")).scalar()
    print(f"raw_transactions loaded: {n:,} rows")


if __name__ == "__main__":
    data = read_excel()
    print(f"Rows read from Excel: {len(data):,}")
    copy_to_postgres(data)
