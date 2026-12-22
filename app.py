"""
Zippto Night Owl — Interactive Executive Dashboard (Streamlit + DuckDB + Plotly)
India AI Open · Round 2 · Data Analyst (Gen AI) Build
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.ask_data import SUGGESTED_QUESTIONS, answer_question, run_safe_sql

ROOT = Path(__file__).resolve().parent
DATA_PROC = ROOT / "data" / "processed"
TABLES = ROOT / "outputs" / "tables"
SUMMARY_PATH = ROOT / "outputs" / "summary_metrics.json"

st.set_page_config(
    page_title="Zippto Night Owl — Analytics Dashboard",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle editorial styling
st.markdown(
    """
    <style>
    .block-container { padding-top: 1.4rem; padding-bottom: 2rem; }
    .kpi-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 8px;
    }
    .kpi-label { font-size: 0.78rem; font-weight: 600; color: #475569; text-transform: uppercase; letter-spacing: 0.03em; }
    .kpi-value { font-size: 1.48rem; font-weight: 700; color: #0F172A; margin-top: 3px; }
    .kpi-sub { font-size: 0.78rem; color: #64748B; margin-top: 2px; }
    .verdict-box {
        background: linear-gradient(90deg, #0F172A 0%, #1E293B 100%);
        color: #FFFFFF;
        padding: 16px 20px;
        border-radius: 10px;
        border-left: 5px solid #F59E0B;
        margin-bottom: 14px;
    }
    .verdict-box h4 { margin: 0 0 4px 0; color: #FBBF24; font-size: 0.92rem; letter-spacing: 0.04em; text-transform: uppercase; }
    .verdict-box p { margin: 0; color: #F1F5F9; font-size: 0.98rem; line-height: 1.45; }
    </style>
    """,
    unsafe_allow_html=True,
)


def kpi_html(label: str, value: str, sub: str = "") -> str:
    return f'<div class="kpi-card"><div class="kpi-label">{label}</div><div class="kpi-value">{value}</div><div class="kpi-sub">{sub}</div></div>'


def fmt_inr(val: float) -> str:
    if abs(val) >= 1e7:
        return f"₹{val/1e7:.2f} Cr"
    if abs(val) >= 1e5:
        return f"₹{val/1e5:.2f} L"
    return f"₹{val:,.0f}"


@st.cache_resource
def get_duckdb_conn() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute(f"CREATE VIEW fact_orders AS SELECT * FROM read_parquet('{(DATA_PROC / 'fact_orders.parquet').as_posix()}')")
    con.execute(f"CREATE VIEW store_night_costs AS SELECT * FROM read_parquet('{(DATA_PROC / 'store_night_costs.parquet').as_posix()}')")
    con.execute(f"CREATE VIEW exp_user_metrics AS SELECT * FROM read_parquet('{(DATA_PROC / 'exp_user_metrics.parquet').as_posix()}')")
    return con


@st.cache_data
def load_artifacts() -> dict:
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    csvs = {}
    for p in TABLES.glob("*.csv"):
        csvs[p.stem] = pd.read_csv(p)
    return {"summary": summary, "tables": csvs}


@st.cache_data
def query_filtered_summary(
    period: str,
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    week_range: tuple[int, int],
    exp_groups: tuple[str, ...],
) -> dict:
    con = get_duckdb_conn()
    clauses = [f"week_num BETWEEN {week_range[0]} AND {week_range[1]}"]
    if period == "Since Launch (Wks 9–16)":
        clauses.append("since_launch = TRUE")
    elif period == "Pre-Launch (Wks 1–8)":
        clauses.append("since_launch = FALSE")
    if cities:
        c_list = ",".join(f"'{c}'" for c in cities)
        clauses.append(f"city IN ({c_list})")
    if hour_bands:
        h_list = ",".join(f"'{h}'" for h in hour_bands)
        clauses.append(f"hour_band IN ({h_list})")
    if exp_groups:
        e_list = ",".join(f"'{e}'" for e in exp_groups)
        clauses.append(f"experiment_group IN ({e_list})")
    where = "WHERE " + " AND ".join(clauses)

    kpis = con.execute(f"""
        WITH base AS (SELECT * FROM fact_orders {where}),
        cust_cnt AS (SELECT customer_id, COUNT(*) AS n FROM base GROUP BY 1)
        SELECT
            COUNT(*) AS orders,
            COALESCE(SUM(gmv), 0) AS gross_gmv,
            COALESCE(SUM(net_gmv), 0) AS net_gmv,
            COALESCE(AVG(gmv), 0) AS aov,
            COALESCE(AVG(net_revenue), 0) AS avg_net_rev,
            COALESCE(AVG(rider_cost), 0) AS avg_rider,
            COALESCE(AVG(packaging_cost), 0) AS avg_pkg,
            COALESCE(AVG(night_store_cost_alloc), 0) AS avg_store,
            COALESCE(AVG(contribution_margin), 0) AS avg_cm,
            COALESCE(SUM(contribution_margin), 0) AS total_cm,
            COALESCE(100.0 * SUM(is_on_time) / NULLIF(COUNT(*), 0), 0) AS on_time_pct,
            COALESCE(100.0 * SUM(refund_amount) / NULLIF(SUM(gmv), 0), 0) AS refund_rate_pct,
            (SELECT COALESCE(100.0 * SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 0) FROM cust_cnt) AS repeat_rate_pct,
            (SELECT COUNT(*) FROM cust_cnt) AS unique_customers
        FROM base
    """).df().iloc[0].to_dict()

    weekly = con.execute(f"""
        SELECT week_num, week_start, day_part,
               COUNT(*) AS orders,
               SUM(net_gmv) AS net_gmv,
               AVG(gmv) AS aov,
               AVG(contribution_margin) AS avg_cm,
               SUM(contribution_margin) AS total_cm,
               100.0 * SUM(is_on_time) / COUNT(*) AS on_time_pct
        FROM fact_orders {where}
        GROUP BY 1, 2, 3 ORDER BY 1, 3 DESC
    """).df()

    by_hour_band = con.execute(f"""
        SELECT hour_band, day_part, COUNT(*) AS orders,
               AVG(gmv) AS avg_gmv,
               AVG(net_revenue) AS avg_net_rev,
               AVG(rider_cost) AS avg_rider,
               AVG(packaging_cost) AS avg_pkg,
               AVG(night_store_cost_alloc) AS avg_store,
               AVG(contribution_margin) AS avg_cm,
               SUM(contribution_margin) AS total_cm,
               100.0 * SUM(is_on_time) / COUNT(*) AS on_time_pct,
               100.0 * SUM(refund_amount) / SUM(gmv) AS refund_rate_pct
        FROM fact_orders {where}
        GROUP BY 1, 2 ORDER BY 1
    """).df()

    by_hour = con.execute(f"""
        SELECT hour_ist, day_part, COUNT(*) AS orders,
               AVG(gmv) AS avg_gmv,
               AVG(contribution_margin) AS avg_cm,
               SUM(contribution_margin) AS total_cm,
               100.0 * SUM(is_on_time) / COUNT(*) AS on_time_pct
        FROM fact_orders {where}
        GROUP BY 1, 2 ORDER BY 1
    """).df()

    by_city = con.execute(f"""
        SELECT city, day_part, COUNT(*) AS orders,
               SUM(net_gmv) AS net_gmv,
               AVG(gmv) AS aov,
               AVG(net_revenue) AS avg_net_rev,
               AVG(rider_cost) AS avg_rider,
               AVG(packaging_cost) AS avg_pkg,
               AVG(night_store_cost_alloc) AS avg_store,
               AVG(contribution_margin) AS avg_cm,
               SUM(contribution_margin) AS total_cm,
               100.0 * SUM(is_on_time) / COUNT(*) AS on_time_pct,
               100.0 * SUM(refund_amount) / SUM(gmv) AS refund_rate_pct
        FROM fact_orders {where}
        GROUP BY 1, 2 ORDER BY city, day_part DESC
    """).df()

    by_store = con.execute(f"""
        SELECT store_id, city, day_part, COUNT(*) AS orders,
               SUM(net_gmv) AS net_gmv,
               AVG(gmv) AS aov,
               AVG(night_store_cost_alloc) AS avg_store,
               AVG(contribution_margin) AS avg_cm,
               SUM(contribution_margin) AS total_cm,
               100.0 * SUM(is_on_time) / COUNT(*) AS on_time_pct
        FROM fact_orders {where}
        GROUP BY 1, 2, 3 ORDER BY avg_cm ASC
    """).df()

    return {
        "kpis": kpis,
        "weekly": weekly,
        "by_hour_band": by_hour_band,
        "by_hour": by_hour,
        "by_city": by_city,
        "by_store": by_store,
    }


def main() -> None:
    if not SUMMARY_PATH.exists():
        st.error("Processed data not found. Run `python src/run_pipeline.py` first.")
        st.stop()

    con = get_duckdb_conn()
    artifacts = load_artifacts()
    summary = artifacts["summary"]
    tables = artifacts["tables"]

    # Header
    st.title("🦉 Zippto Night Owl Analytics")
    st.caption("India AI Open · Round 2 · Are late-night orders (00:00–04:00 IST) making or losing money?")

    # Sidebar filters
    with st.sidebar:
        st.header("Dashboard Filters")
        period = st.radio(
            "Period",
            ["Since Launch (Wks 9–16)", "All 16 Weeks", "Pre-Launch (Wks 1–8)"],
            index=0,
        )
        all_cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
        sel_cities = st.multiselect("City", all_cities, default=all_cities)
        all_bands = [
            "00-04 Night",
            "04-08 Early Morning",
            "08-12 Morning",
            "12-16 Afternoon",
            "16-20 Evening",
            "20-24 Late Evening",
        ]
        sel_bands = st.multiselect("Hour Band (IST)", all_bands, default=all_bands)
        if period == "Since Launch (Wks 9–16)":
            w_min, w_max = 9, 16
        elif period == "Pre-Launch (Wks 1–8)":
            w_min, w_max = 1, 8
        else:
            w_min, w_max = 1, 16
        week_range = st.slider("Week Range", min_value=w_min, max_value=w_max, value=(w_min, w_max))
        sel_exp = st.multiselect("Experiment Group", ["free_delivery", "control"], default=["free_delivery", "control"])
        st.divider()
        st.markdown("**Data basis:** Cleaned, deduplicated, non-test, delivered orders (IST timestamps, refunds linked via parent `order_id`).")
        st.markdown("**Cost sheet:** 22% goods margin + delivery fee − rider cost (₹34/₹42/₹58) − ₹7 pkg − ₹2,300/night/enabled store.")

    if not sel_cities or not sel_bands or not sel_exp:
        st.warning("Please select at least one City, Hour Band, and Experiment Group in the sidebar.")
        st.stop()

    data = query_filtered_summary(period, tuple(sel_cities), tuple(sel_bands), week_range, tuple(sel_exp))
    k = data["kpis"]

    tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs([
        "Overview",
        "Unit Economics & Drill-Down",
        "12 Questions (SQL)",
        "A/B Experiment",
        "Data Quality & AI",
        "Bonus: Halo & Forecast",
        "Ask the Data",
    ])

    # ================= TAB 1: OVERVIEW =================
    with tab1:
        q6_rows = pd.DataFrame(summary["twelve_questions"]["Q6"]["rows"])
        n_cm = float(q6_rows.loc[q6_rows["day_part"] == "Night", "contribution_margin_per_order_inr"].iloc[0])
        d_cm = float(q6_rows.loc[q6_rows["day_part"] == "Day", "contribution_margin_per_order_inr"].iloc[0])
        cfo = summary["cfo_totals"]
        st.markdown(
            f"""
            <div class="verdict-box">
                <h4>Executive Decision (CFO Memo Summary)</h4>
                <p><strong>Modify, do not kill — end blanket free delivery at night &amp; prune underperforming dark stores.</strong>
                Overall night orders lose <strong>₹{abs(n_cm):.2f}/order</strong> (total <strong>{fmt_inr(cfo['night_total_cm'])}</strong> over 8 weeks)
                vs <strong>+₹{d_cm:.2f}/order</strong> by day. Free delivery drove higher volume (+{summary['twelve_questions']['Q12']['rows'][0]['lift_pct_free_vs_control']}% lift),
                but waived ₹25/order fee directly deepened per-order losses while night store fixed cost (₹2,300/night/store) drags down low-density cities.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.markdown(kpi_html("Delivered Orders", f"{int(k['orders']):,}", f"{int(k['unique_customers']):,} unique buyers"), unsafe_allow_html=True)
        c2.markdown(kpi_html("Net GMV", fmt_inr(k["net_gmv"]), f"Gross: {fmt_inr(k['gross_gmv'])}"), unsafe_allow_html=True)
        c3.markdown(kpi_html("Avg Order Value", f"₹{k['aov']:.2f}", f"Refund rate: {k['refund_rate_pct']:.2f}%"), unsafe_allow_html=True)
        c4.markdown(kpi_html("CM / Order", f"₹{k['avg_cm']:.2f}", f"Total: {fmt_inr(k['total_cm'])}"), unsafe_allow_html=True)
        c5.markdown(kpi_html("Repeat Rate", f"{k['repeat_rate_pct']:.2f}%", "2+ orders in slice"), unsafe_allow_html=True)
        c6.markdown(kpi_html("On-Time %", f"{k['on_time_pct']:.2f}%", "≤ promised mins"), unsafe_allow_html=True)

        col_a, col_b = st.columns(2)
        with col_a:
            wk = data["weekly"]
            fig_wk = px.bar(
                wk, x="week_num", y="orders", color="day_part",
                color_discrete_map={"Night": "#DC2626", "Day": "#2563EB"},
                barmode="stack",
                labels={"week_num": "Week Number", "orders": "Delivered Orders", "day_part": "Window"},
                title="Weekly Delivered Orders (Filtered)",
            )
            fig_wk.update_layout(height=360, margin=dict(l=20, r=20, t=45, b=20))
            st.plotly_chart(fig_wk, width="stretch")
        with col_b:
            fig_cm_wk = px.line(
                wk, x="week_num", y="avg_cm", color="day_part", markers=True,
                color_discrete_map={"Night": "#DC2626", "Day": "#16A34A"},
                labels={"week_num": "Week Number", "avg_cm": "CM / Order (₹)", "day_part": "Window"},
                title="Weekly Contribution Margin per Order (₹)",
            )
            fig_cm_wk.add_hline(y=0, line_dash="dash", line_color="#0F172A")
            fig_cm_wk.update_layout(height=360, margin=dict(l=20, r=20, t=45, b=20))
            st.plotly_chart(fig_cm_wk, width="stretch")

        st.subheader("Contribution Margin Build-Up (Filtered Slice)")
        wf_fig = go.Figure(go.Waterfall(
            orientation="v",
            measure=["relative", "relative", "relative", "relative", "total"],
            x=["Net Revenue", "Rider Cost", "Packaging Cost", "Night Store Cost", "CM / Order"],
            y=[k["avg_net_rev"], -k["avg_rider"], -k["avg_pkg"], -k["avg_store"], k["avg_cm"]],
            text=[
                f"₹{k['avg_net_rev']:.2f}",
                f"-₹{k['avg_rider']:.2f}",
                f"-₹{k['avg_pkg']:.2f}",
                f"-₹{k['avg_store']:.2f}",
                f"₹{k['avg_cm']:.2f}",
            ],
            textposition="outside",
            increasing={"marker": {"color": "#2563EB"}},
            decreasing={"marker": {"color": "#DC2626"}},
            totals={"marker": {"color": "#16A34A" if k["avg_cm"] >= 0 else "#DC2626"}},
        ))
        wf_fig.update_layout(height=340, margin=dict(l=20, r=20, t=30, b=20), yaxis_title="INR / Order (₹)")
        st.plotly_chart(wf_fig, width="stretch")

    # ================= TAB 2: UNIT ECONOMICS & DRILL-DOWN =================
    with tab2:
        st.subheader("Unit Economics by Hour Band & Exact IST Hour")
        hb = data["by_hour_band"]
        col1, col2 = st.columns(2)
        with col1:
            fig_hb = px.bar(
                hb, x="hour_band", y="avg_cm", color="avg_cm",
                color_continuous_scale=["#DC2626", "#FDE68A", "#16A34A"],
                color_continuous_midpoint=0,
                text=hb["avg_cm"].map(lambda v: f"₹{v:.1f}"),
                title="Contribution Margin / Order by Hour Band",
                labels={"hour_band": "Hour Band (IST)", "avg_cm": "CM / Order (₹)"},
            )
            fig_hb.add_hline(y=0, line_color="#0F172A")
            fig_hb.update_layout(height=360, coloraxis_showscale=False)
            st.plotly_chart(fig_hb, width="stretch")
        with col2:
            hr = data["by_hour"]
            fig_hr = px.bar(
                hr, x="hour_ist", y="avg_cm", color="day_part",
                color_discrete_map={"Night": "#DC2626", "Day": "#0D9488"},
                title="Contribution Margin / Order by Exact IST Hour (0–23)",
                labels={"hour_ist": "Hour of Day (IST)", "avg_cm": "CM / Order (₹)"},
            )
            fig_hr.add_hline(y=0, line_color="#0F172A")
            fig_hr.update_layout(height=360)
            st.plotly_chart(fig_hr, width="stretch")

        st.subheader("City × Store Drill-Down")
        bc = data["by_city"]
        fig_city = px.bar(
            bc, x="city", y="avg_cm", color="day_part", barmode="group",
            color_discrete_map={"Night": "#DC2626", "Day": "#16A34A"},
            text=bc["avg_cm"].map(lambda v: f"₹{v:.1f}"),
            title="CM / Order by City and Window",
            labels={"city": "City", "avg_cm": "CM / Order (₹)"},
        )
        fig_city.add_hline(y=0, line_color="#0F172A")
        st.plotly_chart(fig_city, width="stretch")

        drill_city = st.selectbox("Drill down into City → Store level", sel_cities, index=0)
        st_sub = data["by_store"][data["by_store"]["city"] == drill_city].copy()
        st.dataframe(
            st_sub.style.format({
                "orders": "{:,.0f}", "net_gmv": "₹{:,.0f}", "aov": "₹{:.2f}",
                "avg_store": "₹{:.2f}", "avg_cm": "₹{:.2f}", "total_cm": "₹{:,.0f}",
                "on_time_pct": "{:.2f}%",
            }),
            width="stretch",
            hide_index=True,
        )

        st.divider()
        st.subheader("Interactive Night Break-Even Simulator")
        sc1, sc2, sc3, sc4 = st.columns(4)
        sim_aov = sc1.slider("Target Night AOV (₹)", 300, 1000, int(round(summary["variable_cm_night"]["night_aov"])), 10)
        sim_fee = sc2.slider("Night Delivery Fee (₹)", 0, 60, 25, 5)
        sim_disc = sc3.slider("Avg Discount / Order (₹)", 0, 80, 15, 5)
        sim_rider = sc4.slider("Rider Cost / Order (₹)", 34, 70, 58, 2)
        sim_var_cm = 0.22 * (sim_aov - sim_disc) + sim_fee - sim_rider - 7.0
        if sim_var_cm > 0:
            be_orders = 2300.0 / sim_var_cm
            st.success(f"Variable CM/order = **₹{sim_var_cm:.2f}** → Break-even requires **{be_orders:.1f} orders/store/night** (to cover ₹2,300 fixed store cost).")
        else:
            st.error(f"Variable CM/order = **₹{sim_var_cm:.2f}** (negative even BEFORE fixed store cost!). Raise AOV or delivery fee.")

    # ================= TAB 3: 12 BUSINESS QUESTIONS =================
    with tab3:
        st.subheader("Official Answers to All 12 Business Questions")
        st.caption("Every number below is produced directly by the DuckDB SQL queries in `sql/02_twelve_questions.sql` and matches the PDF report.")
        q_labels = {
            "Q1": "How many delivered orders are there after cleaning (all 16 weeks)?",
            "Q2": "Net GMV (GMV minus refunds) by city since launch, ranked.",
            "Q3": "Share of orders since launch that are night orders (%).",
            "Q4": "Average order value (GMV) of night and day orders since launch.",
            "Q5": "On-time % (delivered within promised minutes) for night and day orders since launch.",
            "Q6": "Contribution margin per order for night and day orders since launch (incl. zero-order store-nights).",
            "Q7": "Which city has the most negative contribution margin per night order?",
            "Q8": "Night repeat rate: of customers with a night order since launch, what % placed 2 or more?",
            "Q9": "Refund rate (refunded GMV as % of GMV) for night and day orders since launch.",
            "Q10": "How many duplicate order rows did you remove?",
            "Q11": "How many raw rows have timestamps in UTC?",
            "Q12": "Experiment: night orders per assigned user (free delivery vs control) & % lift.",
        }
        for qk, qtext in q_labels.items():
            qobj = summary["twelve_questions"][qk]
            with st.expander(f"**{qk}.** {qtext}", expanded=(qk in ["Q1", "Q6", "Q7", "Q12"])):
                st.dataframe(pd.DataFrame(qobj["rows"]), width="stretch", hide_index=True)
                st.code(qobj["sql"], language="sql")

    # ================= TAB 4: A/B EXPERIMENT =================
    with tab4:
        st.subheader("M4 Experiment Readout: Free Delivery (₹0) vs Control (₹25)")
        srm = summary["srm"]
        cb = summary["city_balance_chi2"]
        m1, m2, m3, m4 = st.columns(4)
        m1.markdown(kpi_html("Free Delivery Users", f"{srm['n_free_delivery']:,}", f"{srm['pct_free_delivery']}% split"), unsafe_allow_html=True)
        m2.markdown(kpi_html("Control Users", f"{srm['n_control']:,}", f"{100-srm['pct_free_delivery']:.3f}% split"), unsafe_allow_html=True)
        m3.markdown(kpi_html("SRM Chi-Square p", f"{srm['p_value']:.4f}", "PASS (no SRM)" if not srm["srm_detected"] else "WARNING: SRM"), unsafe_allow_html=True)
        m4.markdown(kpi_html("City Balance p", f"{cb['p_value']:.4f}", "PASS (balanced)" if cb["p_value"] > 0.05 else "Check"), unsafe_allow_html=True)

        st.markdown("**1. Pre-Launch Covariate Balance Check (Randomization Integrity)**")
        st.dataframe(tables["m4_balance_check"], width="stretch", hide_index=True)

        st.markdown("**2. Primary & Secondary Treatment Effects (Welch t-test, 95% CI)**")
        eff_df = tables["m4_experiment_effects"]
        st.dataframe(
            eff_df[["metric", "scope", "mean_treat", "mean_ctrl", "diff", "ci_low", "ci_high", "rel_lift_pct", "p_value", "significant_5pct"]],
            width="stretch",
            hide_index=True,
        )

        st.markdown("**3. Weekly Novelty Effect Check (Weeks 9–16)**")
        nov = tables["m4_weekly_novelty"]
        nt = summary["novelty_trend"]
        st.info(
            f"Lift trend slope: **{nt['slope_pct_pts_per_week']:+.2f} pp/week** (p = {nt['p_value']:.4f}). "
            f"Early avg (Wks 9–10): **+{nt['early_w1_w2_avg_lift_pct']:.2f}%** vs Late avg (Wks 15–16): **+{nt['late_w7_w8_avg_lift_pct']:.2f}%**."
        )
        c1, c2 = st.columns(2)
        with c1:
            fig_n1 = go.Figure()
            fig_n1.add_trace(go.Scatter(x=nov["week_num"], y=nov["mean_treat"], mode="lines+markers", name="Free Delivery (₹0)", line=dict(color="#2563EB", width=2.5)))
            fig_n1.add_trace(go.Scatter(x=nov["week_num"], y=nov["mean_ctrl"], mode="lines+markers", name="Control (₹25)", line=dict(color="#64748B", width=2.5, dash="dash")))
            fig_n1.update_layout(title="Weekly Night Orders / Assigned User", xaxis_title="Week", yaxis_title="Orders / User", height=350)
            st.plotly_chart(fig_n1, width="stretch")
        with c2:
            fig_n2 = go.Figure()
            err_hi = nov["ci_high"] / nov["mean_ctrl"] * 100 - nov["rel_lift_pct"]
            err_lo = nov["rel_lift_pct"] - nov["ci_low"] / nov["mean_ctrl"] * 100
            fig_n2.add_trace(go.Scatter(
                x=nov["week_num"], y=nov["rel_lift_pct"], mode="lines+markers", name="Lift % (95% CI)",
                error_y=dict(type="data", symmetric=False, array=err_hi, arrayminus=err_lo),
                line=dict(color="#0D9488", width=2.5),
            ))
            fig_n2.add_hline(y=0, line_dash="dash", line_color="#0F172A")
            fig_n2.update_layout(title="Weekly Relative Lift % (Novelty Test)", xaxis_title="Week", yaxis_title="Lift %", height=350)
            st.plotly_chart(fig_n2, width="stretch")

        st.markdown("**4. City-Level Heterogeneous Treatment Effect**")
        st.dataframe(tables["m4_city_heterogeneity"], width="stretch", hide_index=True)

    # ================= TAB 5: DATA QUALITY & AI JUDGMENT =================
    with tab5:
        st.subheader("M1 Data Quality Audit Trail (Before & After Counts)")
        st.dataframe(tables["m1_data_quality_audit"], width="stretch", hide_index=True)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**City Spelling Variants Normalized**")
            st.dataframe(tables["m1_city_spelling_fixes"], width="stretch", hide_index=True)
        with c2:
            st.markdown("**Key Trap Diagnostics**")
            ua = summary["utc_and_refund_audit"]
            st.write(f"- Raw UTC rows (`legacy_pos`): **{ua['raw_utc_rows']:,}**")
            st.write(f"- Raw rows night/day flipped if UTC unfixed: **{ua['raw_night_day_flipped']:,}**")
            st.write(f"- Clean delivered flipped if UTC unfixed: **{ua['clean_deliv_flipped']:,}**")
            st.write(f"- Refunds crossing night/day boundary (+6h lag): **{ua['refund_boundary_crossed']:,}**")
            st.markdown("**Duplicate Rows Removed by Status**")
            st.dataframe(tables["m1_duplicate_breakdown"], width="stretch", hide_index=True)

        st.divider()
        st.subheader("M7 AI Judgment Log")
        st.markdown(
            """
| Dimension | Details |
|---|---|
| **Where AI helped** | Drafting DuckDB SQL boilerplate (UTC→IST window, store-night cross-join grid, `exp_user_metrics`), Plotly dashboard layout, and ReportLab PDF scaffolding. |
| **How I verified it** | Cross-checked raw vs cleaned counts at every step, confirmed pre-launch night orders = **0** after UTC→IST fix, validated duplicate pairs had identical fields post-normalization, verified **0** missing refund parents, and verified **100%** SQL-to-report number parity. |
| **One concrete place AI was wrong** | An initial AI-suggested SQL query deduplicated with `SELECT DISTINCT *` (finding only **1,133** duplicates) and grouped refunds by `refund.created_at_ist`. Auditing caught **2,569 hidden cross-system/spelling duplicates** (total **3,702** `order_id` duplicates) and **4,303 refunds** stamped exactly +6h later that crossed the midnight boundary! |
            """
        )

    # ================= TAB 6: BONUS HALO & FORECAST =================
    with tab6:
        st.subheader("Bonus #1: Do Night Users Order More During the Day? (Halo Check)")
        st.dataframe(tables["bonus1_halo_did"], width="stretch", hide_index=True)
        hd = summary["halo_did"]
        c1, c2 = st.columns(2)
        c1.info(
            f"**Observational DiD (Correlational):** Night adopters changed day orders by "
            f"**{hd['did_day_orders_per_user']['diff']:+.3f} orders/user** vs Day-Only users "
            f"(p = {hd['did_day_orders_per_user']['p_value']:.4f}). *Caveat: self-selection — heavy users adopt night delivery.*"
        )
        c2.success(
            f"**Experimental ITT (Causal):** Free-delivery vs control changed post-launch day orders by "
            f"**{hd['itt_day_orders_per_user']['diff']:+.3f} orders/user** "
            f"({hd['itt_day_orders_per_user']['rel_lift_pct']:+.2f}%, p = {hd['itt_day_orders_per_user']['p_value']:.4f})."
        )

        st.divider()
        st.subheader("Bonus #2: 4-Week Night Demand Forecast (Holt-Winters Seasonal Model)")
        fm = summary["forecast_metrics"]
        fc1, fc2, fc3, fc4 = st.columns(4)
        fc1.markdown(kpi_html("Next 28 Days Forecast", f"{int(fm['next_28d_total_orders']):,}", f"95% CI: {int(fm['total_95_low']):,}–{int(fm['total_95_high']):,}"), unsafe_allow_html=True)
        fc2.markdown(kpi_html("vs Last 28 Days", f"{fm['pct_change_vs_last_28d']:+.2f}%", f"Actual: {fm['last_28d_actual_orders']:,}"), unsafe_allow_html=True)
        fc3.markdown(kpi_html("Holdout MAE (14d)", f"{fm['mae']:.1f} orders", f"Seasonal Naive: {fm['seasonal_naive_mae']:.1f}"), unsafe_allow_html=True)
        fc4.markdown(kpi_html("Holdout MAPE (14d)", f"{fm['mape_pct']:.2f}%", f"RMSE: {fm['rmse']:.1f}"), unsafe_allow_html=True)

        actual = tables["bonus2_daily_night_actuals"].copy()
        actual["order_date"] = pd.to_datetime(actual["order_date"])
        fc = tables["bonus2_forecast_4weeks"].copy()
        fc["date"] = pd.to_datetime(fc["date"])

        fig_fc = go.Figure()
        fig_fc.add_trace(go.Scatter(x=actual["order_date"], y=actual["night_orders"], mode="lines+markers", name="Actual Daily Night Orders", line=dict(color="#0F172A", width=2)))
        fig_fc.add_trace(go.Scatter(x=fc["date"], y=fc["forecast_orders"], mode="lines", name="4-Week Forecast", line=dict(color="#2563EB", width=2.5, dash="dash")))
        fig_fc.add_trace(go.Scatter(x=pd.concat([fc["date"], fc["date"][::-1]]), y=pd.concat([fc["upper_95"], fc["lower_95"][::-1]]), fill="toself", fillcolor="rgba(37,99,235,0.14)", line=dict(color="rgba(255,255,255,0)"), name="95% Interval"))
        fig_fc.add_trace(go.Scatter(x=pd.concat([fc["date"], fc["date"][::-1]]), y=pd.concat([fc["upper_80"], fc["lower_80"][::-1]]), fill="toself", fillcolor="rgba(37,99,235,0.24)", line=dict(color="rgba(255,255,255,0)"), name="80% Interval"))
        fig_fc.update_layout(height=390, xaxis_title="Date", yaxis_title="Daily Night Orders")
        st.plotly_chart(fig_fc, width="stretch")

        st.markdown("**City-Level 4-Week Projection**")
        st.dataframe(tables["bonus2_forecast_by_city"], width="stretch", hide_index=True)

    # ================= TAB 7: ASK THE DATA CHAT =================
    with tab7:
        st.subheader("Bonus #3: Ask the Data (Live Natural-Language → DuckDB SQL)")
        st.caption("No API key required — runs deterministically against the live cleaned DuckDB dataset and shows every SQL query.")

        if "chat_history" not in st.session_state:
            st.session_state.chat_history = []

        # Quick suggestion pills
        st.markdown("**Try a question:**")
        pcols = st.columns(3)
        for idx, sq in enumerate(SUGGESTED_QUESTIONS[:6]):
            if pcols[idx % 3].button(sq, key=f"sq_{idx}", width="stretch"):
                sql_out, df_out, msg_out = answer_question(sq, con, tables["bonus2_forecast_4weeks"], tables["m1_data_quality_audit"])
                st.session_state.chat_history.append({"q": sq, "msg": msg_out, "sql": sql_out, "df": df_out})

        user_q = st.chat_input("Ask anything about Zippto Night Owl (e.g., 'refund rate in Bengaluru at night')...")
        if user_q:
            sql_out, df_out, msg_out = answer_question(user_q, con, tables["bonus2_forecast_4weeks"], tables["m1_data_quality_audit"])
            st.session_state.chat_history.append({"q": user_q, "msg": msg_out, "sql": sql_out, "df": df_out})

        for item in reversed(st.session_state.chat_history[-8:]):
            with st.chat_message("user"):
                st.write(item["q"])
            with st.chat_message("assistant"):
                st.markdown(item["msg"])
                st.dataframe(item["df"], width="stretch", hide_index=True)
                with st.expander("View generated DuckDB SQL"):
                    st.code(item["sql"], language="sql")

        with st.expander("Advanced: Run Custom Read-Only SQL (`SELECT` / `WITH`)"):
            default_sql = "SELECT city, COUNT(*) AS night_orders, ROUND(AVG(contribution_margin), 2) AS avg_cm FROM fact_orders WHERE since_launch = TRUE AND day_part = 'Night' GROUP BY 1 ORDER BY 3 ASC"
            custom_sql = st.text_area("DuckDB SQL against `fact_orders`, `store_night_costs`, `exp_user_metrics`:", value=default_sql, height=110)
            if st.button("Run SQL"):
                try:
                    res = run_safe_sql(custom_sql, con)
                    st.dataframe(res, width="stretch", hide_index=True)
                except Exception as exc:
                    st.error(f"Query error: {exc}")


if __name__ == "__main__":
    main()
