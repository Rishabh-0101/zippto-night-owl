"""
Zippto Night Owl — Master Analytics Pipeline
Runs DuckDB SQL transformations, exports processed tables, executes statistical
experiment tests, bonus halo DiD + ITT analysis, and 4-week demand forecasting.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from sklearn.metrics import mean_absolute_error, mean_squared_error

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql"
DATA_PROC = ROOT / "data" / "processed"
OUT_TABLES = ROOT / "outputs" / "tables"
OUT_CHARTS = ROOT / "outputs" / "charts"
OUT_SUMMARY = ROOT / "outputs" / "summary_metrics.json"

DATA_PROC.mkdir(parents=True, exist_ok=True)
OUT_TABLES.mkdir(parents=True, exist_ok=True)
OUT_CHARTS.mkdir(parents=True, exist_ok=True)


def welch_diff(a: np.ndarray, b: np.ndarray, alpha: float = 0.05) -> dict:
    """Two-sided Welch t-test for (treatment a - control b) with 95% CI."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    a = a[~np.isnan(a)]
    b = b[~np.isnan(b)]
    m_a, m_b = float(a.mean()), float(b.mean())
    v_a, v_b = float(a.var(ddof=1)), float(b.var(ddof=1))
    n_a, n_b = len(a), len(b)
    diff = m_a - m_b
    se = np.sqrt(v_a / n_a + v_b / n_b)
    df = (v_a / n_a + v_b / n_b) ** 2 / (
        (v_a / n_a) ** 2 / (n_a - 1) + (v_b / n_b) ** 2 / (n_b - 1)
    )
    t_stat = diff / se if se > 0 else 0.0
    p_val = float(2 * stats.t.sf(abs(t_stat), df))
    t_crit = float(stats.t.ppf(1 - alpha / 2, df))
    ci_lo, ci_hi = diff - t_crit * se, diff + t_crit * se
    rel_lift = (diff / m_b * 100.0) if m_b != 0 else np.nan
    return {
        "n_treat": n_a,
        "n_ctrl": n_b,
        "mean_treat": m_a,
        "mean_ctrl": m_b,
        "diff": diff,
        "se": float(se),
        "ci_low": float(ci_lo),
        "ci_high": float(ci_hi),
        "rel_lift_pct": float(rel_lift),
        "t_stat": float(t_stat),
        "p_value": p_val,
        "significant_5pct": bool(p_val < 0.05),
    }


def extract_named_queries(sql_text: str) -> dict[str, str]:
    """Split 02_twelve_questions.sql by -- [Q#] markers."""
    pattern = re.compile(r"--\s*\[(Q\d+)\]\s*\n(.*?)(?=(?:--\s*Q\d+:|$))", re.S)
    queries = {}
    for m in pattern.finditer(sql_text):
        qname = m.group(1)
        qsql = m.group(2).strip().rstrip(";")
        queries[qname] = qsql
    return queries


def main() -> None:
    print("1/6 Running DuckDB SQL cleaning & fact table build...")
    con = duckdb.connect(str(DATA_PROC / "zippto.duckdb"))
    # Execute relative to project root
    sql_clean = (SQL_DIR / "01_clean_and_audit.sql").read_text(encoding="utf-8")
    # Make CSV paths absolute so script works from any cwd
    sql_clean = sql_clean.replace("'data/raw/", f"'{(ROOT / 'data' / 'raw').as_posix()}/")
    con.execute(sql_clean)

    # Save Data Quality audit table
    dq_df = con.execute("SELECT * FROM dq_audit_summary ORDER BY step_order").df()
    dq_df.to_csv(OUT_TABLES / "m1_data_quality_audit.csv", index=False)

    # Raw city spelling normalization table
    city_map_df = con.execute("""
        SELECT city_raw, city AS city_clean, COUNT(*) AS raw_rows
        FROM staged_orders
        GROUP BY 1, 2
        ORDER BY 2, 3 DESC
    """).df()
    city_map_df.to_csv(OUT_TABLES / "m1_city_spelling_fixes.csv", index=False)

    # Exact UTC->IST misclassification audit
    utc_audit = con.execute("""
        SELECT
            (SELECT COUNT(*) FROM raw_orders WHERE source_system = 'legacy_pos') AS raw_utc_rows,
            (SELECT COUNT(*) FROM raw_orders WHERE source_system = 'app') AS raw_ist_rows,
            (SELECT COUNT(*) FROM staged_orders
             WHERE (naive_hour < 4) <> (EXTRACT(HOUR FROM created_at_ist) < 4)) AS raw_night_day_flipped,
            (SELECT COUNT(*) FROM staged_orders
             WHERE rn_order_id = 1 AND is_test = FALSE AND status = 'DELIVERED'
               AND (naive_hour < 4) <> (EXTRACT(HOUR FROM created_at_ist) < 4)) AS clean_deliv_flipped,
            (SELECT COUNT(*) FROM clean_ledger r
             JOIN clean_ledger p ON REGEXP_REPLACE(r.order_id, '-R$', '') = p.order_id
             WHERE r.status = 'REFUNDED'
               AND (EXTRACT(HOUR FROM r.created_at_ist) < 4) <> (EXTRACT(HOUR FROM p.created_at_ist) < 4)) AS refund_boundary_crossed
    """).df().iloc[0].to_dict()
    utc_audit = {k: int(v) for k, v in utc_audit.items()}

    # Extra duplicate breakdown
    dup_breakdown = con.execute("""
        SELECT
            status,
            COUNT(*) AS dup_rows_removed
        FROM staged_orders
        WHERE rn_order_id > 1
        GROUP BY 1
        ORDER BY 2 DESC
    """).df()
    dup_breakdown.to_csv(OUT_TABLES / "m1_duplicate_breakdown.csv", index=False)

    print("2/6 Running all 12 official business questions (SQL)...")
    q_sql_text = (SQL_DIR / "02_twelve_questions.sql").read_text(encoding="utf-8")
    q_dict = extract_named_queries(q_sql_text)
    q_results = {}
    for qname, qsql in q_dict.items():
        df_q = con.execute(qsql).df()
        df_q.to_csv(OUT_TABLES / f"{qname.lower()}_result.csv", index=False)
        q_results[qname] = {
            "sql": qsql,
            "rows": json.loads(df_q.to_json(orient="records", date_format="iso")),
        }

    print("3/6 Running Unit Economics tables (SQL)...")
    ue_sql = (SQL_DIR / "03_unit_economics.sql").read_text(encoding="utf-8")
    ue_parts = [p.strip() for p in ue_sql.split(";") if p.strip() and "SELECT" in p.upper()]
    ue_names = ["ue_by_hour_band", "ue_by_city_daypart", "ue_by_hour", "ue_by_store_night"]
    for name, stmt in zip(ue_names, ue_parts):
        con.execute(stmt).df().to_csv(OUT_TABLES / f"{name}.csv", index=False)

    # Weekly KPI summary table (16 weeks)
    weekly_kpi = con.execute("""
        SELECT
            week_num,
            week_start,
            day_part,
            COUNT(*) AS orders,
            ROUND(SUM(gmv), 2) AS gross_gmv,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(AVG(contribution_margin), 2) AS avg_cm,
            ROUND(SUM(contribution_margin), 2) AS total_cm,
            ROUND(100.0 * SUM(is_on_time) / COUNT(*), 2) AS on_time_pct,
            ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
        FROM fact_orders
        GROUP BY 1, 2, 3
        ORDER BY 1, 3 DESC
    """).df()
    weekly_kpi.to_csv(OUT_TABLES / "weekly_kpi_summary.csv", index=False)

    # Cancellation diagnostics (excluded from delivered KPIs)
    cancel_diag = con.execute("""
        SELECT
            CASE WHEN created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' THEN 'Post-Launch' ELSE 'Pre-Launch' END AS period,
            CASE WHEN EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3 THEN 'Night' ELSE 'Day' END AS day_part,
            SUM(CASE WHEN status = 'DELIVERED' THEN 1 ELSE 0 END) AS delivered,
            SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled,
            ROUND(100.0 * SUM(CASE WHEN status = 'CANCELLED' THEN 1 ELSE 0 END)
                  / COUNT(*), 2) AS cancel_rate_pct
        FROM clean_ledger
        WHERE status IN ('DELIVERED', 'CANCELLED')
        GROUP BY 1, 2
        ORDER BY 1, 2 DESC
    """).df()
    cancel_diag.to_csv(OUT_TABLES / "cancellation_diagnostics.csv", index=False)

    print("4/6 Running M4 Experiment Readout (SRM, balance, ITT, CIs, novelty, heterogeneity)...")
    exp_sql = (SQL_DIR / "04_experiment.sql").read_text(encoding="utf-8")
    exp_parts = [p.strip() for p in exp_sql.split(";") if p.strip()]
    con.execute(exp_parts[0])
    weekly_exp = con.execute(exp_parts[1]).df()

    # Add weekly lift & CI to weekly_exp
    exp_users = con.execute("SELECT * FROM exp_user_metrics").df()
    n_treat = int((exp_users["experiment_group"] == "free_delivery").sum())
    n_ctrl = int((exp_users["experiment_group"] == "control").sum())
    n_total = n_treat + n_ctrl

    # 1. Sample Ratio Mismatch (SRM)
    srm_chi2, srm_p = stats.chisquare([n_treat, n_ctrl], f_exp=[n_total / 2, n_total / 2])
    srm_result = {
        "n_free_delivery": n_treat,
        "n_control": n_ctrl,
        "pct_free_delivery": round(100.0 * n_treat / n_total, 3),
        "chi2": round(float(srm_chi2), 4),
        "p_value": round(float(srm_p), 4),
        "srm_detected": bool(srm_p < 0.01),
    }

    # 2. Pre-launch Randomization / Covariate Balance Check
    t_df = exp_users[exp_users["experiment_group"] == "free_delivery"].copy()
    c_df = exp_users[exp_users["experiment_group"] == "control"].copy()
    city_ct = pd.crosstab(exp_users["city"], exp_users["experiment_group"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(city_ct)

    signup_days_t = (pd.to_datetime(t_df["signup_date"]) - pd.Timestamp("2025-06-30")).dt.days
    signup_days_c = (pd.to_datetime(c_df["signup_date"]) - pd.Timestamp("2025-06-30")).dt.days

    balance_rows = []
    for label, col_t, col_c in [
        ("Pre-launch day orders / user", t_df["pre_day_orders"], c_df["pre_day_orders"]),
        ("Pre-launch day GMV / user (₹)", t_df["pre_day_gmv"], c_df["pre_day_gmv"]),
        ("Pre-launch day CM / user (₹)", t_df["pre_day_cm"], c_df["pre_day_cm"]),
        ("Tenure (days since 2025-06-30)", signup_days_t, signup_days_c),
    ]:
        res = welch_diff(col_t, col_c)
        balance_rows.append({"covariate": label, **res})
    balance_df = pd.DataFrame(balance_rows)
    balance_df.to_csv(OUT_TABLES / "m4_balance_check.csv", index=False)

    # 3. Primary & Secondary Treatment Effects
    fact_post_night = con.execute("""
        SELECT * FROM fact_orders WHERE since_launch = TRUE AND day_part = 'Night'
    """).df()
    nt_ord = fact_post_night[fact_post_night["experiment_group"] == "free_delivery"]
    nc_ord = fact_post_night[fact_post_night["experiment_group"] == "control"]

    # Repeat frequency conditional on night conversion
    t_conv = t_df[t_df["converted_night"] == 1]
    c_conv = c_df[c_df["converted_night"] == 1]

    effect_specs = [
        ("Night conversion rate (ITT, %)", t_df["converted_night"] * 100, c_df["converted_night"] * 100, "ITT (all 42k users)"),
        ("Night orders / assigned user (ITT)", t_df["post_night_orders"], c_df["post_night_orders"], "ITT (all 42k users)"),
        ("Night orders / night buyer (Freq)", t_conv["post_night_orders"], c_conv["post_night_orders"], "Conditional on >=1 night order"),
        ("Night repeat buyer % (cond.)", (t_conv["post_night_orders"] >= 2).astype(float) * 100, (c_conv["post_night_orders"] >= 2).astype(float) * 100, "Conditional on >=1 night order"),
        ("Night AOV / order (₹, cond.)", nt_ord["gmv"], nc_ord["gmv"], "Order-level (caveat: selection bias)"),
        ("Night CM / order (₹, cond.)", nt_ord["contribution_margin"], nc_ord["contribution_margin"], "Order-level (incl. store cost)"),
        ("Night Net Rev / order (₹, cond.)", nt_ord["net_revenue"], nc_ord["net_revenue"], "Order-level"),
        ("Night CM / assigned user (ITT, ₹)", t_df["post_night_cm"], c_df["post_night_cm"], "ITT (unbiased causal)"),
        ("Night CM net refunds / user (ITT, ₹)", t_df["post_night_cm_net_ref"], c_df["post_night_cm_net_ref"], "ITT sensitivity"),
        ("Post-launch DAY orders / user (ITT)", t_df["post_day_orders"], c_df["post_day_orders"], "ITT halo/cannibalization check"),
        ("Post-launch TOTAL CM / user (ITT, ₹)", t_df["post_total_cm"], c_df["post_total_cm"], "ITT overall business impact"),
    ]
    effect_rows = []
    for metric, a, b, scope in effect_specs:
        res = welch_diff(a, b)
        effect_rows.append({"metric": metric, "scope": scope, **res})
    effects_df = pd.DataFrame(effect_rows)
    effects_df.to_csv(OUT_TABLES / "m4_experiment_effects.csv", index=False)

    # 4. Weekly Novelty Effect Check (with order-level user-clustered? Exact user-week counts!)
    user_week_night = con.execute("""
        SELECT
            e.customer_id,
            e.experiment_group,
            w.week_num,
            COALESCE(o.cnt, 0) AS orders
        FROM dim_experiment e
        CROSS JOIN (SELECT DISTINCT week_num FROM fact_orders WHERE since_launch = TRUE) w
        LEFT JOIN (
            SELECT customer_id, week_num, COUNT(*) AS cnt
            FROM fact_orders
            WHERE since_launch = TRUE AND day_part = 'Night'
            GROUP BY 1, 2
        ) o ON e.customer_id = o.customer_id AND w.week_num = o.week_num
    """).df()
    novelty_rows = []
    for wk in sorted(user_week_night["week_num"].unique()):
        sub = user_week_night[user_week_night["week_num"] == wk]
        ta = sub[sub["experiment_group"] == "free_delivery"]["orders"].values
        cb = sub[sub["experiment_group"] == "control"]["orders"].values
        res = welch_diff(ta, cb)
        novelty_rows.append({
            "week_num": int(wk),
            "launch_week": int(wk - 8),
            "free_delivery_orders": int(ta.sum()),
            "control_orders": int(cb.sum()),
            **res,
        })
    novelty_df = pd.DataFrame(novelty_rows)
    # Add week_start
    wk_starts = weekly_exp[["week_num", "week_start"]].drop_duplicates()
    novelty_df = novelty_df.merge(wk_starts, on="week_num", how="left")
    novelty_df.to_csv(OUT_TABLES / "m4_weekly_novelty.csv", index=False)

    # Trend test on weekly relative lift %
    slope, intercept, r_val, p_trend, std_err = stats.linregress(
        novelty_df["launch_week"], novelty_df["rel_lift_pct"]
    )
    novelty_trend = {
        "slope_pct_pts_per_week": round(float(slope), 3),
        "r_squared": round(float(r_val ** 2), 3),
        "p_value": round(float(p_trend), 4),
        "early_w1_w2_avg_lift_pct": round(float(novelty_df[novelty_df["launch_week"].isin([1, 2])]["rel_lift_pct"].mean()), 2),
        "late_w7_w8_avg_lift_pct": round(float(novelty_df[novelty_df["launch_week"].isin([7, 8])]["rel_lift_pct"].mean()), 2),
        "wk9_lift_pct": round(float(novelty_df.loc[novelty_df["launch_week"] == 1, "rel_lift_pct"].iloc[0]), 2),
        "wk16_lift_pct": round(float(novelty_df.loc[novelty_df["launch_week"] == 8, "rel_lift_pct"].iloc[0]), 2),
    }

    # 5. City-level Heterogeneous Treatment Effect
    city_exp_rows = []
    for city_name in sorted(exp_users["city"].unique()):
        sub = exp_users[exp_users["city"] == city_name]
        ta = sub[sub["experiment_group"] == "free_delivery"]
        cb = sub[sub["experiment_group"] == "control"]
        freq = welch_diff(ta["post_night_orders"], cb["post_night_orders"])
        cm_u = welch_diff(ta["post_night_cm"], cb["post_night_cm"])
        city_exp_rows.append({
            "city": city_name,
            "n_free_delivery": len(ta),
            "n_control": len(cb),
            "orders_per_user_treat": round(freq["mean_treat"], 4),
            "orders_per_user_ctrl": round(freq["mean_ctrl"], 4),
            "freq_lift_pct": round(freq["rel_lift_pct"], 2),
            "freq_p_value": round(freq["p_value"], 6),
            "cm_per_user_diff_inr": round(cm_u["diff"], 2),
            "cm_per_user_p_value": round(cm_u["p_value"], 6),
        })
    pd.DataFrame(city_exp_rows).to_csv(OUT_TABLES / "m4_city_heterogeneity.csv", index=False)

    print("5/6 Running Bonus #1 (Halo Effect) & Bonus #2 (4-Week Forecast)...")
    # Bonus #1: Observational DiD table from SQL
    halo_sql = (SQL_DIR / "05_bonus_halo.sql").read_text(encoding="utf-8")
    halo_did_df = con.execute(halo_sql).df()
    halo_did_df.to_csv(OUT_TABLES / "bonus1_halo_did.csv", index=False)

    # Difference-in-Differences estimate (Night Adopter vs Day Only)
    adopters = exp_users[exp_users["post_night_orders"] >= 1]
    day_only = exp_users[exp_users["post_night_orders"] == 0]
    did_day_orders = welch_diff(
        adopters["post_day_orders"] - adopters["pre_day_orders"],
        day_only["post_day_orders"] - day_only["pre_day_orders"],
    )
    did_day_cm = welch_diff(
        adopters["post_day_cm"] - adopters["pre_day_cm"],
        day_only["post_day_cm"] - day_only["pre_day_cm"],
    )

    # Experimental ITT halo check (unbiased!)
    itt_day_orders = welch_diff(t_df["post_day_orders"], c_df["post_day_orders"])
    itt_day_cm = welch_diff(t_df["post_day_cm"], c_df["post_day_cm"])

    # Bonus #2: 4-week Daily Night Demand Forecast (Holt-Winters additive, weekly period=7)
    daily_night = con.execute("""
        SELECT
            order_date,
            COUNT(*) AS night_orders,
            ROUND(SUM(gmv), 2) AS night_gmv,
            ROUND(SUM(contribution_margin), 2) AS night_cm
        FROM fact_orders
        WHERE since_launch = TRUE AND day_part = 'Night'
        GROUP BY 1
        ORDER BY 1
    """).df()
    daily_night["order_date"] = pd.to_datetime(daily_night["order_date"])
    daily_night = daily_night.set_index("order_date").asfreq("D")
    daily_night.to_csv(OUT_TABLES / "bonus2_daily_night_actuals.csv")

    y = daily_night["night_orders"].astype(float)
    # Holdout evaluation: train on first 42 days (6 weeks), validate on last 14 days (2 weeks)
    train, test = y.iloc[:42], y.iloc[42:]
    hw_val = ExponentialSmoothing(
        train, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated"
    ).fit(optimized=True)
    pred_val = hw_val.forecast(len(test))
    val_mae = float(mean_absolute_error(test, pred_val))
    val_rmse = float(np.sqrt(mean_squared_error(test, pred_val)))
    val_mape = float(np.mean(np.abs((test - pred_val) / test)) * 100.0)

    # Naive seasonal baseline (same day last week) for benchmark
    naive_pred = train.iloc[-7:].values
    naive_pred = np.tile(naive_pred, 2)
    naive_mae = float(mean_absolute_error(test, naive_pred))

    # Fit on all 56 days and forecast next 28 days (4 weeks: 2026-11-23 .. 2026-12-20)
    hw_full = ExponentialSmoothing(
        y, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated"
    ).fit(optimized=True)
    fc_mean = hw_full.forecast(28)
    resid_std = float(np.std(hw_full.resid, ddof=1))
    # Horizon-adjusted uncertainty (mild growth over h steps)
    h = np.arange(1, 29)
    sigma_h = resid_std * np.sqrt(1 + 0.01 * (h - 1))
    fc_df = pd.DataFrame({
        "date": fc_mean.index.strftime("%Y-%m-%d"),
        "forecast_orders": np.round(fc_mean.values, 1),
        "lower_80": np.round(np.maximum(0, fc_mean.values - 1.2816 * sigma_h), 1),
        "upper_80": np.round(fc_mean.values + 1.2816 * sigma_h, 1),
        "lower_95": np.round(np.maximum(0, fc_mean.values - 1.96 * sigma_h), 1),
        "upper_95": np.round(fc_mean.values + 1.96 * sigma_h, 1),
        "day_of_week": fc_mean.index.day_name(),
    })
    fc_df.to_csv(OUT_TABLES / "bonus2_forecast_4weeks.csv", index=False)

    # Weekly aggregated forecast summary
    fc_df["forecast_week"] = ["Wk 17 (Nov 23–29)", "Wk 18 (Nov 30–Dec 6)", "Wk 19 (Dec 7–13)", "Wk 20 (Dec 14–20)"][0:1] * 0 + [
        f"Wk {17 + i // 7}" for i in range(28)
    ]
    fc_weekly = fc_df.groupby("forecast_week", sort=False).agg(
        forecast_orders=("forecast_orders", "sum"),
        lower_95=("lower_95", "sum"),
        upper_95=("upper_95", "sum"),
    ).reset_index()
    fc_weekly.to_csv(OUT_TABLES / "bonus2_forecast_weekly.csv", index=False)

    # City-level 4-week forecast
    city_fc_rows = []
    for city_name in sorted(exp_users["city"].unique()):
        cy = con.execute(f"""
            SELECT order_date, COUNT(*) AS cnt
            FROM fact_orders
            WHERE since_launch = TRUE AND day_part = 'Night' AND city = '{city_name}'
            GROUP BY 1 ORDER BY 1
        """).df()
        cy["order_date"] = pd.to_datetime(cy["order_date"])
        cs = cy.set_index("order_date").asfreq("D")["cnt"].fillna(0).astype(float)
        cm_mod = ExponentialSmoothing(
            cs, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated"
        ).fit(optimized=True)
        cf = cm_mod.forecast(28)
        city_fc_rows.append({
            "city": city_name,
            "last_4w_actual": int(cs.iloc[-28:].sum()),
            "next_4w_forecast": round(float(cf.sum()), 0),
            "avg_daily_forecast": round(float(cf.mean()), 1),
            "pct_vs_last_4w": round(float((cf.sum() / cs.iloc[-28:].sum() - 1) * 100), 2),
        })
    pd.DataFrame(city_fc_rows).to_csv(OUT_TABLES / "bonus2_forecast_by_city.csv", index=False)

    print("6/6 Exporting processed Parquet files & summary_metrics.json...")
    # Export fact_orders to compact Parquet for blazing-fast Streamlit dashboard
    con.execute(f"""
        COPY (
            SELECT
                order_id, customer_id, store_id, city, order_date, hour_ist, day_part, hour_band,
                since_launch, week_num, week_start, gmv, discount, delivery_fee, promo_code,
                promised_minutes, delivered_minutes, is_on_time, refund_amount, is_refunded,
                net_gmv, experiment_group, net_revenue, rider_cost, packaging_cost,
                night_store_cost_alloc, contribution_margin, contribution_margin_net_refunds
            FROM fact_orders
        ) TO '{(DATA_PROC / "fact_orders.parquet").as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD);
    """)
    con.execute(f"""
        COPY store_night_costs TO '{(DATA_PROC / "store_night_costs.parquet").as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD);
    """)
    con.execute(f"""
        COPY exp_user_metrics TO '{(DATA_PROC / "exp_user_metrics.parquet").as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD);
    """)

    # Key CFO headline totals
    cfo_totals = con.execute("""
        SELECT
            SUM(CASE WHEN day_part = 'Night' THEN 1 ELSE 0 END) AS night_orders,
            SUM(CASE WHEN day_part = 'Day' THEN 1 ELSE 0 END) AS day_orders,
            ROUND(SUM(CASE WHEN day_part = 'Night' THEN gmv ELSE 0 END), 2) AS night_gmv,
            ROUND(SUM(CASE WHEN day_part = 'Night' THEN net_gmv ELSE 0 END), 2) AS night_net_gmv,
            ROUND(SUM(CASE WHEN day_part = 'Night' THEN net_revenue ELSE 0 END), 2) AS night_net_revenue,
            ROUND(SUM(CASE WHEN day_part = 'Night' THEN rider_cost ELSE 0 END), 2) AS night_rider_cost,
            ROUND(SUM(CASE WHEN day_part = 'Night' THEN packaging_cost ELSE 0 END), 2) AS night_packaging_cost,
            ROUND(SUM(CASE WHEN day_part = 'Night' THEN night_store_cost_alloc ELSE 0 END), 2) AS night_store_cost,
            ROUND(SUM(CASE WHEN day_part = 'Night' THEN contribution_margin ELSE 0 END), 2) AS night_total_cm,
            ROUND(SUM(CASE WHEN day_part = 'Night' THEN contribution_margin_net_refunds ELSE 0 END), 2) AS night_total_cm_net_ref,
            ROUND(SUM(CASE WHEN day_part = 'Day' THEN contribution_margin ELSE 0 END), 2) AS day_total_cm,
            ROUND(AVG(CASE WHEN day_part = 'Night' AND experiment_group = 'control' THEN contribution_margin END), 2) AS night_cm_ctrl_per_order,
            ROUND(AVG(CASE WHEN day_part = 'Night' AND experiment_group = 'free_delivery' THEN contribution_margin END), 2) AS night_cm_free_per_order
        FROM fact_orders
        WHERE since_launch = TRUE
    """).df().iloc[0].to_dict()

    # What about excluding fixed night store cost (marginal variable CM per night order)?
    var_cm_night = con.execute("""
        SELECT
            ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_all_night,
            ROUND(AVG(CASE WHEN experiment_group = 'control' THEN net_revenue - rider_cost - packaging_cost END), 2) AS var_cm_ctrl_night,
            ROUND(AVG(CASE WHEN experiment_group = 'free_delivery' THEN net_revenue - rider_cost - packaging_cost END), 2) AS var_cm_free_night,
            ROUND(AVG(gmv), 2) AS night_aov
        FROM fact_orders
        WHERE since_launch = TRUE AND day_part = 'Night'
    """).df().iloc[0].to_dict()

    summary = {
        "utc_and_refund_audit": utc_audit,
        "twelve_questions": q_results,
        "srm": srm_result,
        "city_balance_chi2": {"chi2": round(float(city_chi2), 4), "p_value": round(float(city_p), 4)},
        "novelty_trend": novelty_trend,
        "halo_did": {
            "did_day_orders_per_user": did_day_orders,
            "did_day_cm_per_user": did_day_cm,
            "itt_day_orders_per_user": itt_day_orders,
            "itt_day_cm_per_user": itt_day_cm,
        },
        "forecast_metrics": {
            "model": "Holt-Winters Additive Exponential Smoothing (seasonal_periods=7)",
            "holdout_days": 14,
            "mae": round(val_mae, 2),
            "rmse": round(val_rmse, 2),
            "mape_pct": round(val_mape, 2),
            "seasonal_naive_mae": round(naive_mae, 2),
            "next_28d_total_orders": round(float(fc_df["forecast_orders"].sum()), 0),
            "last_28d_actual_orders": int(y.iloc[-28:].sum()),
            "pct_change_vs_last_28d": round(float((fc_df["forecast_orders"].sum() / y.iloc[-28:].sum() - 1) * 100), 2),
            "total_95_low": round(float(fc_df["lower_95"].sum()), 0),
            "total_95_high": round(float(fc_df["upper_95"].sum()), 0),
        },
        "cfo_totals": cfo_totals,
        "variable_cm_night": var_cm_night,
    }
    OUT_SUMMARY.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    con.close()

    print("\n=== PIPELINE COMPLETE ===")
    for k in ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8", "Q9", "Q10", "Q11", "Q12"]:
        print(f"{k}: {q_results[k]['rows']}")
    print("SRM:", srm_result)
    print("City balance p:", round(float(city_p), 4))
    print("Novelty trend:", novelty_trend)
    print("CFO totals:", cfo_totals)
    print("Variable CM night:", var_cm_night)
    print("Forecast metrics:", summary["forecast_metrics"])


if __name__ == "__main__":
    main()
