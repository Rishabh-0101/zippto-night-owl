"""
Build and execute a clean, self-contained Jupyter Notebook (notebooks/zippto_night_owl_analysis.ipynb)
demonstrating the complete Zippto Night Owl analysis using DuckDB SQL + SciPy + Statsmodels.
"""
from __future__ import annotations

from pathlib import Path
import nbformat as nbf
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NB_PATH = ROOT / "notebooks" / "zippto_night_owl_analysis.ipynb"
NB_PATH.parent.mkdir(parents=True, exist_ok=True)


def build_notebook() -> nbf.NotebookNode:
    nb = nbf.v4.new_notebook()
    cells = []

    cells.append(nbf.v4.new_markdown_cell("""# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?
**India AI Open · Round 2 · Data Analyst (Gen AI) Build**

This notebook provides a fully reproducible end-to-end walkthrough of:
1. **M1 Data Quality Audit & Cleaning** (DuckDB SQL)
2. **M2 Unit Economics** (GMV → Net Revenue → Rider, Packaging & Store Costs)
3. **M3 All 12 Official Business Questions** (Exact SQL + Results)
4. **M4 Free-Delivery A/B Experiment Readout** (SRM, balance, Welch t-tests, CIs, novelty check)
5. **Bonus #1 & #2** (Day-Order Halo Check & 4-Week Night Demand Forecast)

*Definitions:* **Night** = `00:00–04:00 IST`. **Since launch** = `≥ 28 September 2026, 00:00 IST`. Cleaned, deduplicated, non-test, **delivered** orders only."""))

    cells.append(nbf.v4.new_code_cell("""from pathlib import Path
import json
import duckdb
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()
con = duckdb.connect(':memory:')
for tbl in ['fact_orders', 'store_night_costs', 'exp_user_metrics']:
    pq = (ROOT / 'data' / 'processed' / f'{tbl}.parquet').as_posix()
    con.execute(f"CREATE VIEW {tbl} AS SELECT * FROM read_parquet('{pq}')")
print("Connected to in-memory DuckDB. Views:", con.execute("SHOW TABLES").df()['name'].tolist())"""))

    cells.append(nbf.v4.new_markdown_cell("## 1. M1 — Data Quality Audit Trail"))
    cells.append(nbf.v4.new_code_cell("""dq = pd.read_csv(ROOT / 'outputs' / 'tables' / 'm1_data_quality_audit.csv')
dq"""))

    cells.append(nbf.v4.new_code_cell("""# Verify city spelling normalization & duplicate breakdown
print("City spelling fixes:")
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'm1_city_spelling_fixes.csv'))
print("Duplicates removed by status:")
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'm1_duplicate_breakdown.csv'))"""))

    cells.append(nbf.v4.new_markdown_cell("## 2. M2 — Unit Economics by Hour Band & City (Since Launch)"))
    cells.append(nbf.v4.new_code_cell("""display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'ue_by_hour_band.csv'))
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'ue_by_city_daypart.csv'))"""))

    cells.append(nbf.v4.new_markdown_cell("## 3. M3 — Official Answers to All 12 Business Questions"))
    cells.append(nbf.v4.new_code_cell("""summary = json.loads((ROOT / 'outputs' / 'summary_metrics.json').read_text(encoding='utf-8'))
for qk in [f'Q{i}' for i in range(1, 13)]:
    print(f"\\n=== {qk} ===")
    print(summary['twelve_questions'][qk]['sql'])
    display(pd.DataFrame(summary['twelve_questions'][qk]['rows']))"""))

    cells.append(nbf.v4.new_markdown_cell("## 4. M4 — Free Delivery A/B Experiment Readout"))
    cells.append(nbf.v4.new_code_cell("""print("Sample Ratio Mismatch (SRM):", summary['srm'])
print("City balance chi-square:", summary['city_balance_chi2'])
print("\\nCovariate balance:")
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'm4_balance_check.csv'))
print("\\nTreatment Effects (Welch t-test, 95% CI):")
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'm4_experiment_effects.csv'))
print("\\nWeekly Novelty Check (Weeks 9-16):")
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'm4_weekly_novelty.csv'))
print("Novelty trend:", summary['novelty_trend'])
print("\\nCity heterogeneity:")
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'm4_city_heterogeneity.csv'))"""))

    cells.append(nbf.v4.new_markdown_cell("## 5. Bonus #1 (Day-Order Halo) & Bonus #2 (4-Week Night Demand Forecast)"))
    cells.append(nbf.v4.new_code_cell("""print("Bonus #1 — Observational DiD (Night Adopter vs Day Only):")
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'bonus1_halo_did.csv'))
print("Experimental ITT day orders diff:", summary['halo_did']['itt_day_orders_per_user'])
print("\\nBonus #2 — 4-Week Holt-Winters Forecast Metrics:", summary['forecast_metrics'])
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'bonus2_forecast_by_city.csv'))
display(pd.read_csv(ROOT / 'outputs' / 'tables' / 'bonus2_forecast_weekly.csv'))
con.close()"""))

    nb["cells"] = cells
    nb["metadata"] = {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"},
    }
    return nb


def main() -> None:
    nb = build_notebook()
    client = NotebookClient(nb, timeout=120, kernel_name="python3", resources={"metadata": {"path": str(ROOT)}})
    client.execute()
    nbf.write(nb, NB_PATH)
    print("Built and executed notebook:", NB_PATH)


if __name__ == "__main__":
    main()
