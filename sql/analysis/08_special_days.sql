-- How different are event days and days beside a holiday from the usual same weekday?
WITH daily AS (
    SELECT
        service_date, weekday_no, week_start, event_name, is_bridge_day,
        SUM(meals_wanted) AS meals_wanted,
        SUM(leftover)     AS leftover,
        SUM(prepared)     AS prepared,
        SUM(sold_out)     AS sold_out
    FROM v_session_day
    WHERE has_booking_data = 1
    GROUP BY service_date
),
typical AS (
    SELECT weekday_no, AVG(meals_wanted) AS typical_wanted
    FROM daily
    WHERE event_name IS NULL AND is_bridge_day = 0
    GROUP BY weekday_no
)
SELECT
    CASE
        WHEN d.event_name IS NOT NULL THEN 'Event day'
        WHEN d.is_bridge_day = 1 THEN 'Day beside a holiday'
        ELSE 'Normal day'
    END                                                              AS day_type,
    COUNT(*)                                                         AS days,
    ROUND(100.0 * (SUM(d.meals_wanted) / SUM(t.typical_wanted) - 1), 1) AS demand_vs_usual_pct,
    ROUND(100.0 * SUM(d.leftover) / SUM(d.prepared), 1)              AS leftover_pct,
    ROUND(100.0 * SUM(d.sold_out) / SUM(d.meals_wanted), 1)          AS sold_out_pct
FROM daily AS d
JOIN typical AS t USING (weekday_no)
GROUP BY day_type
ORDER BY demand_vs_usual_pct;
