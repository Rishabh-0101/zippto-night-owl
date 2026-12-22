-- =============================================================================
-- 05_bonus_halo.sql
-- Zippto Night Owl | Bonus #1: Day-Order Halo Effect (Pre vs Post DiD Check)
-- =============================================================================

-- Compare day-time ordering before vs after launch for customers who adopted
-- night delivery vs those who never ordered at night (DiD controls for baseline activity).
WITH user_flags AS (
    SELECT
        customer_id,
        experiment_group,
        city,
        CASE WHEN post_night_orders >= 1 THEN 'Night Adopter' ELSE 'Day Only' END AS user_segment,
        pre_day_orders,
        post_day_orders,
        pre_day_gmv,
        post_day_gmv,
        pre_day_cm,
        post_day_cm,
        post_night_orders,
        post_night_cm
    FROM exp_user_metrics
)
SELECT
    user_segment,
    COUNT(*) AS users,
    ROUND(AVG(pre_day_orders), 3) AS avg_pre_day_orders,
    ROUND(AVG(post_day_orders), 3) AS avg_post_day_orders,
    ROUND(AVG(post_day_orders - pre_day_orders), 3) AS diff_day_orders,
    ROUND(100.0 * (AVG(post_day_orders) / NULLIF(AVG(pre_day_orders), 0) - 1), 2) AS pct_change_day_orders,
    ROUND(AVG(pre_day_gmv), 2) AS avg_pre_day_gmv,
    ROUND(AVG(post_day_gmv), 2) AS avg_post_day_gmv,
    ROUND(AVG(post_day_cm - pre_day_cm), 2) AS diff_day_cm,
    ROUND(AVG(post_night_cm), 2) AS avg_post_night_cm
FROM user_flags
GROUP BY user_segment
ORDER BY user_segment DESC;
