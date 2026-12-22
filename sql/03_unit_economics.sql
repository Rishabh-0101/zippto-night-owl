-- =============================================================================
-- 03_unit_economics.sql
-- Zippto Night Owl | Unit Economics Waterfall by Day Part, Hour Band & City
-- =============================================================================

-- 1. Margin waterfall by Hour Band (since launch)
SELECT
    hour_band,
    day_part,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(gmv - discount), 2) AS avg_gmv_after_discount,
    ROUND(AVG(0.22 * (gmv - discount)), 2) AS avg_goods_margin,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(rider_cost), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
    ROUND(AVG(night_store_cost_alloc), 2) AS avg_store_cost,
    ROUND(AVG(contribution_margin), 2) AS avg_contribution_margin,
    ROUND(SUM(contribution_margin), 2) AS total_contribution_margin,
    ROUND(AVG(contribution_margin_net_refunds), 2) AS avg_cm_net_refunds
FROM fact_orders
WHERE since_launch = TRUE
GROUP BY hour_band, day_part
ORDER BY hour_band;

-- 2. Margin waterfall by City x Day Part (since launch)
SELECT
    city,
    day_part,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(rider_cost), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
    ROUND(AVG(night_store_cost_alloc), 2) AS avg_store_cost,
    ROUND(AVG(contribution_margin), 2) AS avg_contribution_margin,
    ROUND(SUM(contribution_margin), 2) AS total_contribution_margin,
    ROUND(100.0 * SUM(is_on_time) / COUNT(*), 2) AS on_time_pct,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM fact_orders
WHERE since_launch = TRUE
GROUP BY city, day_part
ORDER BY day_part DESC, avg_contribution_margin ASC;

-- 3. Margin by exact IST Hour (0–23) since launch
SELECT
    hour_ist,
    day_part,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(rider_cost), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
    ROUND(AVG(night_store_cost_alloc), 2) AS avg_store_cost,
    ROUND(AVG(contribution_margin), 2) AS avg_contribution_margin,
    ROUND(SUM(contribution_margin), 2) AS total_contribution_margin
FROM fact_orders
WHERE since_launch = TRUE
GROUP BY hour_ist, day_part
ORDER BY hour_ist;

-- 4. Store-level Night Economics (since launch)
SELECT
    store_id,
    city,
    COUNT(*) AS night_orders,
    ROUND(COUNT(*) / 56.0, 2) AS orders_per_night,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(night_store_cost_alloc), 2) AS avg_store_cost_per_order,
    ROUND(AVG(contribution_margin), 2) AS avg_cm_per_order,
    ROUND(SUM(contribution_margin), 2) AS total_cm_inr
FROM fact_orders
WHERE since_launch = TRUE AND day_part = 'Night'
GROUP BY store_id, city
ORDER BY avg_cm_per_order ASC;
