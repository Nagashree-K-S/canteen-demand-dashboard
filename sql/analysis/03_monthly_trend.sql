-- How does demand change through the year? Per open day, so short months compare fairly.
SELECT
    month_start,
    COUNT(DISTINCT service_date)                                       AS open_days,
    SUM(meals_wanted)                                                  AS meals_wanted,
    ROUND(1.0 * SUM(meals_wanted) / COUNT(DISTINCT service_date), 1)   AS meals_wanted_per_day,
    ROUND(100.0 * SUM(leftover) / SUM(prepared), 1)                    AS leftover_pct
FROM v_session_day
WHERE has_booking_data = 1
GROUP BY month_start
ORDER BY month_start;
