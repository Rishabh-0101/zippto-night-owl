-- =============================================================================
-- 01_clean_and_audit.sql
-- Zippto Night Owl | Data Ingestion, Cleaning, Normalization & Quality Audit
-- Engine: DuckDB SQL
-- =============================================================================

-- 1. Load raw source tables (keep created_at as VARCHAR to preserve exact UTC 'Z' vs IST format)
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv_auto('data/raw/orders.csv', header=true, all_varchar=false, types={'created_at': 'VARCHAR'});

CREATE OR REPLACE TABLE dim_customers AS
SELECT * FROM read_csv_auto('data/raw/customers.csv', header=true);

CREATE OR REPLACE TABLE dim_stores AS
SELECT * FROM read_csv_auto('data/raw/stores.csv', header=true);

CREATE OR REPLACE TABLE dim_riders AS
SELECT * FROM read_csv_auto('data/raw/riders.csv', header=true);

CREATE OR REPLACE TABLE dim_experiment AS
SELECT * FROM read_csv_auto('data/raw/experiment_assignment.csv', header=true);

CREATE OR REPLACE TABLE cost_rider_by_hour AS
SELECT * FROM read_csv_auto('data/raw/cost_rider_by_hour.csv', header=true);

-- 2. Standardize timestamps to IST (UTC+05:30; India has no DST), normalize city names,
--    and assign deterministic row numbers to catch BOTH exact and cross-system duplicates.
CREATE OR REPLACE TABLE staged_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    CASE LOWER(TRIM(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr'       THEN 'Bengaluru'
        WHEN 'mumbai'    THEN 'Mumbai'
        WHEN 'bombay'    THEN 'Mumbai'
        WHEN 'gurugram'  THEN 'Gurugram'
        WHEN 'gurgaon'   THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd'       THEN 'Hyderabad'
        ELSE TRIM(city)
    END AS city,
    created_at AS created_at_raw,
    source_system,
    -- Convert legacy_pos UTC timestamps ('...Z') to IST (+05:30). Keep app timestamps as IST.
    CASE
        WHEN source_system = 'legacy_pos' THEN
            CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL 330 MINUTE
        ELSE
            CAST(created_at AS TIMESTAMP)
    END AS created_at_ist,
    -- Naive hour before UTC->IST fix (kept solely for audit comparison)
    EXTRACT(HOUR FROM CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP)) AS naive_hour,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test,
    ROW_NUMBER() OVER (
        PARTITION BY order_id
        ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at
    ) AS rn_order_id
FROM raw_orders;

-- 3. Deduplicated, non-test unified ledger (DELIVERED + CANCELLED + REFUNDED)
CREATE OR REPLACE TABLE clean_ledger AS
SELECT *
FROM staged_orders
WHERE rn_order_id = 1
  AND is_test = FALSE;

-- 4. Separate refund rows and link back to their parent delivered order via order_id (strip '-R')
CREATE OR REPLACE TABLE clean_refunds AS
SELECT
    order_id AS refund_order_id,
    REGEXP_REPLACE(order_id, '-R$', '') AS parent_order_id,
    created_at_ist AS refund_created_at_ist,
    ABS(gmv) AS refund_amount
FROM clean_ledger
WHERE status = 'REFUNDED';

-- 5. Calendar grid of all night-enabled store-nights since launch (2026-09-28 .. 2026-11-22)
--    Explicitly includes store-nights with 0 orders so fixed night costs are never dropped.
CREATE OR REPLACE TABLE store_night_grid AS
WITH post_launch_dates AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
night_stores AS (
    SELECT store_id, city
    FROM dim_stores
    WHERE night_enabled = TRUE
)
SELECT
    ns.store_id,
    ns.city,
    pld.night_date,
    2300.0 AS night_store_cost_inr
FROM night_stores ns
CROSS JOIN post_launch_dates pld;

-- 6. Order-level counts per active store-night
CREATE OR REPLACE TABLE store_night_orders AS
SELECT
    s.store_id,
    CAST(s.created_at_ist AS DATE) AS night_date,
    COUNT(*) AS night_order_count
FROM clean_ledger s
WHERE s.status = 'DELIVERED'
  AND s.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
  AND EXTRACT(HOUR FROM s.created_at_ist) BETWEEN 0 AND 3
GROUP BY 1, 2;

-- 7. Store-night cost allocation table (tracks zero-order store-nights explicitly too)
CREATE OR REPLACE TABLE store_night_costs AS
SELECT
    g.store_id,
    g.city,
    g.night_date,
    g.night_store_cost_inr,
    COALESCE(o.night_order_count, 0) AS night_order_count,
    CASE
        WHEN COALESCE(o.night_order_count, 0) > 0
            THEN g.night_store_cost_inr / o.night_order_count
        ELSE NULL
    END AS allocated_cost_per_order
FROM store_night_grid g
LEFT JOIN store_night_orders o
    ON g.store_id = o.store_id AND g.night_date = o.night_date;

-- 8. Master cleaned DELIVERED orders fact table enriched with refunds, costs, dims & experiment
CREATE OR REPLACE TABLE fact_orders AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.source_system,
    o.created_at_ist,
    CAST(o.created_at_ist AS DATE) AS order_date,
    CAST(EXTRACT(HOUR FROM o.created_at_ist) AS INT) AS hour_ist,
    CASE
        WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3 THEN 'Night'
        ELSE 'Day'
    END AS day_part,
    CASE
        WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3  THEN '00-04 Night'
        WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 4 AND 7  THEN '04-08 Early Morning'
        WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 8 AND 11 THEN '08-12 Morning'
        WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 12 AND 15 THEN '12-16 Afternoon'
        WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 16 AND 19 THEN '16-20 Evening'
        ELSE '20-24 Late Evening'
    END AS hour_band,
    CASE
        WHEN o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' THEN TRUE
        ELSE FALSE
    END AS since_launch,
    CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', CAST(o.created_at_ist AS DATE)) / 7) + 1 AS INT) AS week_num,
    CAST(DATE '2026-08-03' + INTERVAL 7 DAY * FLOOR(DATEDIFF('day', DATE '2026-08-03', CAST(o.created_at_ist AS DATE)) / 7) AS DATE) AS week_start,
    o.gmv,
    o.discount,
    o.delivery_fee,
    COALESCE(o.promo_code, 'NONE') AS promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    CASE WHEN o.delivered_minutes <= o.promised_minutes THEN 1 ELSE 0 END AS is_on_time,
    -- Linked refund (joined via parent_order_id, NOT refund timestamp!)
    COALESCE(r.refund_amount, 0.0) AS refund_amount,
    CASE WHEN r.refund_order_id IS NOT NULL THEN 1 ELSE 0 END AS is_refunded,
    o.gmv - COALESCE(r.refund_amount, 0.0) AS net_gmv,
    -- Dimension attributes
    c.signup_date,
    st.night_enabled,
    e.experiment_group,
    -- Unit economics per cost_sheet.json:
    --   Net revenue = 22% * (GMV - discount) + delivery_fee
    --   Costs       = rider_cost_by_hour + ₹7 packaging + allocated night store cost
    0.22 * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    cr.rider_cost_per_order AS rider_cost,
    7.0 AS packaging_cost,
    CASE
        WHEN o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
         AND EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3
            THEN COALESCE(snc.allocated_cost_per_order, 0.0)
        ELSE 0.0
    END AS night_store_cost_alloc,
    -- Contribution Margin (official cost_sheet.json formula)
    (0.22 * (o.gmv - o.discount) + o.delivery_fee)
      - cr.rider_cost_per_order
      - 7.0
      - CASE
            WHEN o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
             AND EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3
                THEN COALESCE(snc.allocated_cost_per_order, 0.0)
            ELSE 0.0
        END AS contribution_margin,
    -- Sensitivity: Contribution Margin net of refunded goods margin (22% of refund_amount)
    (0.22 * (o.gmv - COALESCE(r.refund_amount, 0.0) - o.discount) + o.delivery_fee)
      - cr.rider_cost_per_order
      - 7.0
      - CASE
            WHEN o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
             AND EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3
                THEN COALESCE(snc.allocated_cost_per_order, 0.0)
            ELSE 0.0
        END AS contribution_margin_net_refunds
FROM clean_ledger o
LEFT JOIN clean_refunds r
    ON o.order_id = r.parent_order_id
LEFT JOIN dim_customers c
    ON o.customer_id = c.customer_id
LEFT JOIN dim_stores st
    ON o.store_id = st.store_id
LEFT JOIN dim_experiment e
    ON o.customer_id = e.customer_id
LEFT JOIN cost_rider_by_hour cr
    ON EXTRACT(HOUR FROM o.created_at_ist) = cr.hour
LEFT JOIN store_night_costs snc
    ON o.store_id = snc.store_id
   AND CAST(o.created_at_ist AS DATE) = snc.night_date
WHERE o.status = 'DELIVERED';

-- 9. Data Quality Audit Summary Table
CREATE OR REPLACE TABLE dq_audit_summary AS
SELECT 1 AS step_order, 'Raw rows ingested' AS issue,
       (SELECT COUNT(*) FROM raw_orders) AS rows_before,
       (SELECT COUNT(*) FROM raw_orders) AS rows_affected,
       (SELECT COUNT(*) FROM raw_orders) AS rows_after,
       'Loaded orders.csv (16 weeks: 3 Aug – 22 Nov 2026 IST; refunds cross into 23 Nov)' AS fix_applied
UNION ALL
SELECT 2, 'UTC timestamps (source_system = legacy_pos)',
       (SELECT COUNT(*) FROM raw_orders),
       (SELECT COUNT(*) FROM raw_orders WHERE source_system = 'legacy_pos'),
       (SELECT COUNT(*) FROM raw_orders),
       'Converted ISO-8601 UTC (...Z) to IST (+05:30). Prevents 17,710 raw (15,602 clean delivered) night/day misclassifications.'
UNION ALL
SELECT 3, 'Duplicate order_id rows (incl. cross-system & exact)',
       (SELECT COUNT(*) FROM raw_orders),
       (SELECT COUNT(*) FROM staged_orders WHERE rn_order_id > 1),
       (SELECT COUNT(*) FROM staged_orders WHERE rn_order_id = 1),
       'Deduplicated by order_id preferring app source (1,133 exact + 2,569 cross-system/spelling dups = 3,702 total removed).'
UNION ALL
SELECT 4, 'Test/QA orders (is_test = TRUE, C_TEST_QA, ₹1 GMV)',
       (SELECT COUNT(*) FROM staged_orders WHERE rn_order_id = 1),
       (SELECT COUNT(*) FROM staged_orders WHERE rn_order_id = 1 AND is_test = TRUE),
       (SELECT COUNT(*) FROM clean_ledger),
       'Removed 900 unique test orders (917 raw rows; 17 were duplicates; 171 had discount > ₹1 GMV).'
UNION ALL
SELECT 5, 'City spelling variants & trailing spaces',
       (SELECT COUNT(*) FROM clean_ledger),
       (SELECT COUNT(*) FROM clean_ledger WHERE city_raw <> city),
       (SELECT COUNT(*) FROM clean_ledger),
       'TRIM + LOWER mapped BLR/Bangalore/bengaluru -> Bengaluru, Bombay/mumbai -> Mumbai, Gurgaon/gurugram -> Gurugram, Hyd/hyderabad -> Hyderabad.'
UNION ALL
SELECT 6, 'Refund rows (negative GMV, -R suffix, +6h timestamp)',
       (SELECT COUNT(*) FROM clean_ledger),
       (SELECT COUNT(*) FROM clean_ledger WHERE status = 'REFUNDED'),
       (SELECT COUNT(*) FROM clean_ledger WHERE status <> 'REFUNDED'),
       'Stripped -R suffix & joined refunds to parent DELIVERED order_id (4,303 refunds crossed night/day boundary if timestamp were used!).'
UNION ALL
SELECT 7, 'Cancelled orders (no delivered_minutes)',
       (SELECT COUNT(*) FROM clean_ledger WHERE status <> 'REFUNDED'),
       (SELECT COUNT(*) FROM clean_ledger WHERE status = 'CANCELLED'),
       (SELECT COUNT(*) FROM fact_orders),
       'Excluded 8,661 cancelled orders from delivered-order KPIs; retained separately for cancellation rate diagnostics.'
ORDER BY step_order;
