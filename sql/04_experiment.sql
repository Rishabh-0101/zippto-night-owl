-- =============================================================================
-- 04_experiment.sql
-- Zippto Night Owl | User-level Experiment Dataset & Weekly Novelty Check
-- =============================================================================

-- 1. User-level dataset across all 42,000 assigned users (for statistical tests in Python)
CREATE OR REPLACE TABLE exp_user_metrics AS
WITH pre_stats AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_day_orders,
        SUM(gmv) AS pre_day_gmv,
        SUM(contribution_margin) AS pre_day_cm
    FROM fact_orders
    WHERE since_launch = FALSE
    GROUP BY customer_id
),
post_night AS (
    SELECT
        customer_id,
        COUNT(*) AS post_night_orders,
        SUM(gmv) AS post_night_gmv,
        SUM(refund_amount) AS post_night_refund,
        SUM(net_revenue) AS post_night_net_rev,
        SUM(contribution_margin) AS post_night_cm,
        SUM(contribution_margin_net_refunds) AS post_night_cm_net_ref,
        AVG(gmv) AS post_night_aov
    FROM fact_orders
    WHERE since_launch = TRUE AND day_part = 'Night'
    GROUP BY customer_id
),
post_day AS (
    SELECT
        customer_id,
        COUNT(*) AS post_day_orders,
        SUM(gmv) AS post_day_gmv,
        SUM(contribution_margin) AS post_day_cm
    FROM fact_orders
    WHERE since_launch = TRUE AND day_part = 'Day'
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    c.city,
    c.signup_date,
    COALESCE(pr.pre_day_orders, 0) AS pre_day_orders,
    COALESCE(pr.pre_day_gmv, 0.0) AS pre_day_gmv,
    COALESCE(pr.pre_day_cm, 0.0) AS pre_day_cm,
    COALESCE(pn.post_night_orders, 0) AS post_night_orders,
    CASE WHEN COALESCE(pn.post_night_orders, 0) >= 1 THEN 1 ELSE 0 END AS converted_night,
    COALESCE(pn.post_night_gmv, 0.0) AS post_night_gmv,
    COALESCE(pn.post_night_refund, 0.0) AS post_night_refund,
    COALESCE(pn.post_night_net_rev, 0.0) AS post_night_net_rev,
    COALESCE(pn.post_night_cm, 0.0) AS post_night_cm,
    COALESCE(pn.post_night_cm_net_ref, 0.0) AS post_night_cm_net_ref,
    COALESCE(pd.post_day_orders, 0) AS post_day_orders,
    COALESCE(pd.post_day_gmv, 0.0) AS post_day_gmv,
    COALESCE(pd.post_day_cm, 0.0) AS post_day_cm,
    COALESCE(pn.post_night_orders, 0) + COALESCE(pd.post_day_orders, 0) AS post_total_orders,
    COALESCE(pn.post_night_cm, 0.0) + COALESCE(pd.post_day_cm, 0.0) AS post_total_cm
FROM dim_experiment e
JOIN dim_customers c ON e.customer_id = c.customer_id
LEFT JOIN pre_stats pr ON e.customer_id = pr.customer_id
LEFT JOIN post_night pn ON e.customer_id = pn.customer_id
LEFT JOIN post_day pd ON e.customer_id = pd.customer_id;

-- 2. Weekly novelty check: free_delivery vs control (Weeks 9 to 16)
SELECT
    f.week_num,
    f.week_start,
    f.experiment_group,
    COUNT(*) AS night_orders,
    COUNT(DISTINCT f.customer_id) AS active_night_users,
    u.assigned_users,
    ROUND(COUNT(*) * 1.0 / u.assigned_users, 5) AS night_orders_per_user,
    ROUND(100.0 * COUNT(DISTINCT f.customer_id) / u.assigned_users, 3) AS weekly_conv_pct,
    ROUND(AVG(f.gmv), 2) AS avg_gmv,
    ROUND(AVG(f.contribution_margin), 2) AS avg_cm_per_order
FROM fact_orders f
JOIN (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM dim_experiment
    GROUP BY experiment_group
) u ON f.experiment_group = u.experiment_group
WHERE f.since_launch = TRUE AND f.day_part = 'Night'
GROUP BY f.week_num, f.week_start, f.experiment_group, u.assigned_users
ORDER BY f.week_num, f.experiment_group;
