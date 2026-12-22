-- =============================================================================
-- 02_twelve_questions.sql
-- Zippto Night Owl | Official Answers to All 12 Business Questions
-- Definitions:
--   Night        = 00:00–03:59:59 IST
--   Since launch = >= 2026-09-28 00:00:00 IST
--   Data         = cleaned, deduplicated, non-test, DELIVERED orders
-- =============================================================================

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
-- [Q1]
SELECT COUNT(*) AS delivered_orders_16w
FROM fact_orders;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
-- [Q2]
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM fact_orders
WHERE since_launch = TRUE
GROUP BY city
ORDER BY net_gmv_inr DESC;

-- Q3: Share of orders since launch that are night orders (%).
-- [Q3]
SELECT
    SUM(CASE WHEN day_part = 'Night' THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN day_part = 'Night' THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_share_pct
FROM fact_orders
WHERE since_launch = TRUE;

-- Q4: Average order value (GMV) of night and of day orders since launch.
-- [Q4]
SELECT
    day_part,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv_inr,
    ROUND(AVG(net_gmv), 2) AS avg_net_gmv_inr
FROM fact_orders
WHERE since_launch = TRUE
GROUP BY day_part
ORDER BY day_part DESC;

-- Q5: On-time % (delivered within promised minutes) for night and day orders since launch.
-- [Q5]
SELECT
    day_part,
    COUNT(*) AS orders,
    SUM(is_on_time) AS on_time_orders,
    ROUND(100.0 * SUM(is_on_time) / COUNT(*), 2) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min
FROM fact_orders
WHERE since_launch = TRUE
GROUP BY day_part
ORDER BY day_part DESC;

-- Q6: Contribution margin per order for night and day orders since launch
--     (net revenue after discounts, minus rider, packaging and night store cost,
--      including store-nights with no orders).
-- [Q6]
WITH store_night_total AS (
    SELECT SUM(night_store_cost_inr) AS total_night_store_cost,
           COUNT(*) AS total_store_nights,
           SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM store_night_costs
)
SELECT
    f.day_part,
    COUNT(*) AS orders,
    ROUND(AVG(f.net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(f.rider_cost), 2) AS avg_rider_cost,
    ROUND(AVG(f.packaging_cost), 2) AS avg_packaging_cost,
    ROUND(
        CASE WHEN f.day_part = 'Night'
             THEN (SELECT total_night_store_cost FROM store_night_total) / COUNT(*)
             ELSE 0.0
        END, 2
    ) AS avg_night_store_cost_incl_zero_nights,
    ROUND(
        AVG(f.net_revenue - f.rider_cost - f.packaging_cost)
        - CASE WHEN f.day_part = 'Night'
               THEN (SELECT total_night_store_cost FROM store_night_total) / COUNT(*)
               ELSE 0.0
          END, 2
    ) AS contribution_margin_per_order_inr,
    ROUND(
        AVG(f.contribution_margin_net_refunds), 2
    ) AS cm_per_order_net_refunds_sensitivity
FROM fact_orders f
WHERE f.since_launch = TRUE
GROUP BY f.day_part
ORDER BY f.day_part DESC;

-- Q7: Which city has the most negative contribution margin per night order?
-- [Q7]
WITH city_store_cost AS (
    SELECT city, SUM(night_store_cost_inr) AS city_night_store_cost
    FROM store_night_costs
    GROUP BY city
)
SELECT
    f.city,
    COUNT(*) AS night_orders,
    ROUND(AVG(f.gmv), 2) AS aov_gmv,
    ROUND(AVG(f.net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(f.rider_cost), 2) AS avg_rider_cost,
    ROUND(AVG(f.packaging_cost), 2) AS avg_packaging_cost,
    ROUND(MAX(csc.city_night_store_cost) / COUNT(*), 2) AS avg_night_store_cost,
    ROUND(AVG(f.net_revenue - f.rider_cost - f.packaging_cost) - MAX(csc.city_night_store_cost) / COUNT(*), 2) AS cm_per_night_order_inr,
    ROUND(SUM(f.net_revenue - f.rider_cost - f.packaging_cost) - MAX(csc.city_night_store_cost), 2) AS total_night_cm_inr
FROM fact_orders f
JOIN city_store_cost csc ON f.city = csc.city
WHERE f.since_launch = TRUE AND f.day_part = 'Night'
GROUP BY f.city
ORDER BY cm_per_night_order_inr ASC;

-- Q8: Night repeat rate: of customers with a night order since launch, what % placed 2 or more?
-- [Q8]
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM fact_orders
    WHERE since_launch = TRUE AND day_part = 'Night'
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
-- [Q9]
SELECT
    day_part,
    COUNT(*) AS orders,
    SUM(is_refunded) AS refunded_orders,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 4) AS refund_rate_gmv_pct,
    ROUND(100.0 * SUM(is_refunded) / COUNT(*), 4) AS refund_rate_order_pct
FROM fact_orders
WHERE since_launch = TRUE
GROUP BY day_part
ORDER BY day_part DESC;

-- Q10: How many duplicate order rows did you remove?
-- [Q10]
SELECT
    COUNT(*) AS duplicate_order_id_rows_removed,
    (SELECT COUNT(*) FROM raw_orders) - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw_orders)) AS exact_full_row_duplicates
FROM staged_orders
WHERE rn_order_id > 1;

-- Q11: How many raw rows have timestamps in UTC?
-- [Q11]
SELECT
    COUNT(*) AS raw_rows_in_utc,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM raw_orders), 2) AS pct_of_raw_rows
FROM raw_orders
WHERE source_system = 'legacy_pos';

-- Q12: Experiment: night orders per assigned user in the free-delivery and control groups
--      since launch, and the % lift.
-- [Q12]
WITH group_users AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM dim_experiment
    GROUP BY experiment_group
),
group_night_orders AS (
    SELECT experiment_group, COUNT(*) AS night_orders
    FROM fact_orders
    WHERE since_launch = TRUE AND day_part = 'Night'
    GROUP BY experiment_group
),
rates AS (
    SELECT
        u.experiment_group,
        u.assigned_users,
        COALESCE(o.night_orders, 0) AS night_orders,
        COALESCE(o.night_orders, 0) * 1.0 / u.assigned_users AS night_orders_per_user
    FROM group_users u
    LEFT JOIN group_night_orders o ON u.experiment_group = o.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(night_orders_per_user, 6) AS night_orders_per_user,
    ROUND(
        100.0 * (
            MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) OVER ()
            / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
            - 1.0
        ), 2
    ) AS lift_pct_free_vs_control
FROM rates
ORDER BY experiment_group;
