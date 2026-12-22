# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

**India AI Open · Round 2 · Data Analyst (Gen AI) Build**

An end-to-end, fully reproducible analytics solution built with **DuckDB SQL, Python (SciPy, Statsmodels, scikit-learn), Plotly, Streamlit, and ReportLab**.

---

## Executive Verdict (TL;DR)

> **MODIFY, DO NOT KILL.** Keep late-night delivery (`00:00–04:00 IST`) live in **Bengaluru & Mumbai**, immediately **end blanket ₹0 free delivery** (restore the ₹25 fee), and **consolidate Gurugram & Hyderabad from 4 → 2 night-enabled dark stores each**.

- **Night CM/order (since launch):** **−₹21.52** (−₹6.32 Lakhs total; −₹24.36/order net of refunds) vs **+₹97.17/order** by day (+₹1.40 Cr total).
- **Variable-margin positive:** **+₹61.99/order** in Control (₹25 fee) before fixed night store cost (₹2,300/store/night) → break-even density is **37.1 orders/store/night**.
- **Critical Experiment Finding:** Headline Q12 shows **+14.85% lift** (0.7467 vs 0.6501 night orders/user), **but it was a launch novelty effect that collapsed from +36.57% in Week 9 to −0.03% in Week 16** (linear decay `−4.26 pp/week`, `R² = 0.814`, `p = 0.0022`).
- **City Divergence:** Bengaluru (**−₹1.77/order**, `SBEN01` already **+₹0.25/order**) & Mumbai (**−₹9.41/order**) vs Gurugram (**−₹50.65/order**) & Hyderabad (**−₹52.14/order**, 83.8% of losses).

---

## Key Visuals

![Unit Economics Waterfall](outputs/charts/01_unit_economics_waterfall.png)
![City Night Economics](outputs/charts/03_city_night_economics.png)
![Experiment Novelty Check](outputs/charts/04_experiment_novelty.png)
![4-Week Night Demand Forecast](outputs/charts/06_forecast_4weeks.png)

---

## Official Answers to All 12 Business Questions

| # | Question | Answer |
|---|---|---|
| **Q1** | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| **Q2** | Net GMV by city since launch, ranked | 1. **Bengaluru** ₹3,21,23,771.74 · 2. **Mumbai** ₹2,91,64,027.49 · 3. **Gurugram** ₹1,70,17,372.66 · 4. **Hyderabad** ₹1,68,15,852.52 |
| **Q3** | Share of orders since launch that are night (%) | **16.8904%** (29,343 / 173,726) |
| **Q4** | AOV (GMV) night vs day since launch | **Night:** ₹475.08 · **Day:** ₹575.30 |
| **Q5** | On-time % night vs day since launch | **Night:** 80.31% (15-min promise) · **Day:** 66.58% (10-min promise) |
| **Q6** | Contribution margin/order night vs day (incl. 0-order store-nights) | **Night:** −₹21.52 (−₹24.36 net refunds) · **Day:** +₹97.17 (+₹94.88 net refunds) |
| **Q7** | City with most negative CM per night order | **Hyderabad** (−₹52.14/order) |
| **Q8** | Night repeat rate (% with 2+ night orders) | **85.72%** (7,687 / 8,968 night buyers) |
| **Q9** | Refund rate (refunded GMV as % of GMV) night vs day | **Night:** 2.7188% (4.62% orders) · **Day:** 1.8104% (2.99% orders) |
| **Q10** | Duplicate order rows removed | **3,702** `order_id` duplicates (1,133 exact + 2,569 cross-system/spelling) |
| **Q11** | Raw rows stamped in UTC | **102,224** (30.04% of 340,249 raw rows; `source_system = 'legacy_pos'`) |
| **Q12** | Experiment: night orders/assigned user & % lift | **Free delivery:** 0.746706 vs **Control:** 0.650129 → **+14.85% lift** |

---

## Project Structure

```text
zippto-night-owl/
├── app.py                              # Live Streamlit dashboard (7 tabs incl. Ask the Data chat)
├── .streamlit/config.toml              # Executive light theme config
├── requirements.txt                    # Python dependencies (Streamlit Cloud ready)
├── sql/
│   ├── 01_clean_and_audit.sql          # UTC→IST fix, dedup, test removal, refund join, store-night grid
│   ├── 02_twelve_questions.sql         # Exact reproducible SQL for Q1–Q12
│   ├── 03_unit_economics.sql           # Hour-band, city, hourly & store-level margin tables
│   ├── 04_experiment.sql               # User-level ITT table & weekly novelty check
│   └── 05_bonus_halo.sql               # Pre/post DiD day-order halo analysis
├── src/
│   ├── run_pipeline.py                 # End-to-end DuckDB + SciPy + Statsmodels pipeline
│   ├── ask_data.py                     # API-key-free NLQ → DuckDB SQL chat engine
│   ├── generate_charts.py              # Publication-grade PNG charts (300 DPI style)
│   ├── build_report.py                 # ReportLab Unicode PDF generator (Page 1 = CFO Memo)
│   └── build_notebook.py               # Generates & executes Jupyter notebook
├── notebooks/
│   └── zippto_night_owl_analysis.ipynb # Fully executed analysis notebook
├── reports/
│   └── Zippto_Night_Owl_Report.pdf     # Complete PDF report (Page 1 = 1-page CFO Memo)
├── data/
│   ├── raw/                            # Original dataset (place or keep zippto_night_owl_v1.1 files)
│   └── processed/                      # Compact Parquet tables + zippto.duckdb
├── outputs/
│   ├── summary_metrics.json            # Single source of truth for dashboard, notebook & PDF
│   ├── charts/                         # 7 generated PNG charts
│   └── tables/                         # All exported CSV audit & result tables
└── SUBMISSION_GUIDE.md                 # GitHub push, Streamlit deploy, 3-line pitch & walkthrough prep
```

---

## Requirements Covered

- **M1 Data Quality (12 pts):** Full audit trail, UTC→IST flip catch (15,484 clean delivered flipped), cross-system dedup catch (3,702 vs 1,133 exact), +6h refund boundary catch (4,303 crossed midnight/4 AM).
- **M2 Unit Economics (18 pts):** Waterfall, hour-band, exact IST hour, city & store-level profitability + break-even simulator + net-of-refunds sensitivity.
- **M3 12 Questions (20 pts):** All answers + exact DuckDB SQL matching repo, dashboard, notebook, and PDF 100%.
- **M4 Experiment Readout (20 pts):** SRM check (`p=0.3389`), covariate balance (honest note on tenure `p=0.0088`), Welch t-tests + 95% CIs, novelty decay (`p=0.0022`), city heterogeneity, causal caveats.
- **M5 Live Dashboard (12 pts):** Interactive filters (period, city, hour band, week, experiment group), City → Store drill-down, incognito-ready with no login.
- **M6 CFO Memo (10 pts):** Standalone Page 1 of `reports/Zippto_Night_Owl_Report.pdf` (decision, 3 evidences, turnaround math, risks).
- **M7 AI Judgment (8 pts):** Specific examples of where AI helped, verification checks, and two real AI bugs caught.
- **Bonus (+30 pts):** (1) Day-order halo DiD + causal ITT, (2) 4-week Holt-Winters night demand forecast benchmarked honestly against seasonal naive, (3) Live API-key-free **"Ask the Data"** chat + safe SQL sandbox in Tab 7.

---

## How to Run Locally

```bash
pip install -r requirements.txt
python src/run_pipeline.py
python src/generate_charts.py
python src/build_report.py
streamlit run app.py
```

*Note: Processed Parquet & JSON files are pre-built so `streamlit run app.py` launches instantaneously on Streamlit Community Cloud without needing to re-run the pipeline.*
