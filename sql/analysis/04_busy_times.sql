-- When do people collect their meals? 15-minute slots, average per open day.
WITH slots AS (
    SELECT
        session_id,
        (CAST(strftime('%H', collected_at) AS INTEGER) * 60
         + CAST(strftime('%M', collected_at) AS INTEGER)) / 15 AS slot
    FROM fact_booking
    WHERE status = 'Collected' AND collected_at IS NOT NULL
),
days AS (
    SELECT COUNT(DISTINCT service_date) AS n FROM fact_booking
)
SELECT
    s.session_name,
    printf('%02d:%02d', slot * 15 / 60, slot * 15 % 60)                         AS slot_start,
    COUNT(*)                                                                    AS meals,
    ROUND(1.0 * COUNT(*) / (SELECT n FROM days), 1)                             AS meals_per_day,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY s.session_id), 1) AS pct_of_session
FROM slots
JOIN dim_session AS s USING (session_id)
GROUP BY s.session_id, s.session_name, slot
ORDER BY s.session_id, slot;
