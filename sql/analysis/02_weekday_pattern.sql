-- Which weekdays are busiest? Bridge days, events and lost-data days are left out.
SELECT
    session_name,
    weekday_no,
    weekday_name,
    COUNT(*)                          AS days,
    ROUND(AVG(meals_wanted), 1)       AS avg_meals_wanted
FROM v_session_day
WHERE has_booking_data = 1 AND is_bridge_day = 0 AND event_name IS NULL
GROUP BY session_id, session_name, weekday_no, weekday_name
ORDER BY session_id, weekday_no;
