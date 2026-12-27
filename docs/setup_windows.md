# Setup on Windows (from zero)

About 30–45 minutes. You need nothing installed to start.

## 1. Install the tools

| Tool | Where | Notes |
|---|---|---|
| Python 3.11 or 3.12 | python.org/downloads | Tick **"Add python.exe to PATH"** on the first screen |
| PostgreSQL 16 | postgresql.org/download/windows (EDB installer) | Remember the password you set for user `postgres`. Keep port 5432 |
| DBeaver Community | dbeaver.io | To browse tables and run SQL |
| Power BI Desktop | Microsoft Store | Free |
| Git | git-scm.com | For GitHub |

## 2. Create the database
Open DBeaver → New connection → PostgreSQL → host `localhost`, port `5432`, user `postgres`, your password → Test connection → Finish. Then open an SQL editor on the `postgres` database and run:

```sql
CREATE DATABASE retail;
```

## 3. Set up the project folder
Unzip the project, open the folder in VS Code or a terminal, then:

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Open `.env` and replace `YOUR_PASSWORD` with your PostgreSQL password.

## 4. Get the data
Download **online_retail_II.zip** from https://archive.ics.uci.edu/dataset/502/online+retail+ii (or Kaggle: "Online Retail II UCI"), unzip it, and put `online_retail_II.xlsx` in `data\raw\`.

## 5. Run everything
```bat
run_all.bat
```

This takes about 3–5 minutes. Reading the Excel file is the slow part. What it does:

| Step | Command | Result |
|---|---|---|
| 1 | `python -m src.load_raw` | `raw_transactions` with 1,067,371 rows |
| 2 | `python -m src.run_sql --all` | star schema, `dq_log`, RFM, churn features |
| 3 | `jupyter nbconvert --execute` (4 notebooks) | charts in `outputs/charts`, model in `models/`, predictions table |
| 4 | `python -m src.build_excel_whatif` | `excel/winback_what_if.xlsx` |
| 5 | `python -m src.export_powerbi --small` | CSVs in `powerbi/exports/` |

## 6. Check it worked
In DBeaver, run `sql/03_data_quality_checks.sql`: every row should say **PASS**. Then run:

```sql
SELECT COUNT(*) FROM fact_invoice_line;   -- 1,027,016
SELECT ROUND(SUM(product_total)) FROM fact_invoice;   -- 18,927,436
```

## Common problems
| Problem | Fix |
|---|---|
| `password authentication failed` | Wrong password in `.env` |
| `database "retail" does not exist` | Run step 2 |
| `FileNotFoundError ... online_retail_II.xlsx` | The file must be in `data\raw\` with exactly that name |
| `'python' is not recognized` | Reinstall Python with "Add to PATH" ticked, then open a new terminal |
| Notebook can't find `src` | Keep the notebooks inside `notebooks\`: they add the project folder with `sys.path.append('..')` |

## 7. Push to GitHub
```bat
git init
git add .
git commit -m "Customer retention and revenue-at-risk analysis"
git branch -M main
git remote add origin https://github.com/<your-username>/customer-retention-analysis.git
git push -u origin main
```
`.gitignore` already keeps the raw data and your `.env` password out of GitHub.
