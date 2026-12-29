-- Which days were far from the previous four same weekdays, without an event or holiday to explain it?
WITH daily AS (
    SELECT service_date, weekday_no, weekday_name, event_name, is_bridge_day,
           SUM(meals_wanted) AS meals_wanted
    FROM v_session_day
    WHERE has_booking_data = 1
    GROUP BY service_date
),
compared AS (
    SELECT *,
        AVG(meals_wanted) OVER last_four AS usual,
        COUNT(*) OVER last_four          AS n_prior
    FROM daily
    WHERE event_name IS NULL AND is_bridge_day = 0
    WINDOW last_four AS (
        PARTITION BY weekday_no ORDER BY service_date ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING
    )
)
SELECT
    service_date,
    weekday_name,
    meals_wanted,
    ROUND(usual, 0)                                     AS usual,
    ROUND(100.0 * (meals_wanted / usual - 1), 1)        AS difference_pct
FROM compared
WHERE n_prior = 4 AND ABS(meals_wanted / usual - 1) > 0.25
ORDER BY service_date;
