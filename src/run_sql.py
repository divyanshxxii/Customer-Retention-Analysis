"""Run one or more .sql files from the sql/ folder in order.

Run:  python -m src.run_sql 01_schema.sql 02_populate.sql
      python -m src.run_sql --all      (runs every numbered build script)
"""
import sys

from src.config import SQL_DIR, get_engine

BUILD_ORDER = ["01_schema.sql", "02_populate.sql", "05_rfm.sql", "06_churn_features.sql"]


def run_file(name: str) -> None:
    sql = (SQL_DIR / name).read_text(encoding="utf-8")
    raw = get_engine().raw_connection()
    try:
        with raw.cursor() as cur:
            cur.execute(sql)
        raw.commit()
    finally:
        raw.close()
    print(f"ran {name}")


if __name__ == "__main__":
    files = BUILD_ORDER if sys.argv[1:] == ["--all"] else sys.argv[1:]
    for f in files:
        run_file(f)
