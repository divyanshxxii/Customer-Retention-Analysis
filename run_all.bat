@echo off
REM Runs the whole project in order. Use from the project folder with the virtual environment active.
setlocal
echo [1/5] Loading raw Excel into PostgreSQL...
python -m src.load_raw || goto :fail
echo [2/5] Building star schema, RFM and churn features...
python -m src.run_sql --all || goto :fail
echo [3/5] Running notebooks...
for %%n in (01_eda 02_rfm 03_churn_model 04_forecast) do (
    jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=1200 notebooks\%%n.ipynb || goto :fail
)
echo [4/5] Building Excel what-if model...
python -m src.build_excel_whatif || goto :fail
echo [5/5] Exporting Power BI files and previews...
python -m src.export_powerbi --small || goto :fail
python -m src.make_dashboard_preview || goto :fail
echo Done.
exit /b 0
:fail
echo FAILED at the step above. See docs\setup_windows.md, "Common problems".
exit /b 1
