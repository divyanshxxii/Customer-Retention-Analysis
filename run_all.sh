#!/usr/bin/env bash
# Runs the whole project in order (Mac / Linux / Git Bash).
set -euo pipefail
cd "$(dirname "$0")"
echo "[1/5] Loading raw Excel into PostgreSQL..."
python -m src.load_raw
echo "[2/5] Building star schema, RFM and churn features..."
python -m src.run_sql --all
echo "[3/5] Running notebooks..."
for n in 01_eda 02_rfm 03_churn_model 04_forecast; do
  jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=1200 "notebooks/$n.ipynb"
done
echo "[4/5] Building Excel what-if model..."
python -m src.build_excel_whatif
echo "[5/5] Exporting Power BI files and previews..."
python -m src.export_powerbi --small
python -m src.make_dashboard_preview
echo "Done."
