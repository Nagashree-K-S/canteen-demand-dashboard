-- Where do leftovers and sold-out dishes happen?
SELECT
    session_name,
    weekday_no,
    weekday_name,
    ROUND(100.0 * SUM(leftover) / SUM(prepared), 1)        AS leftover_pct,
    ROUND(SUM(leftover_cost_inr) / COUNT(*), 0)            AS leftover_cost_inr_per_day,
    ROUND(100.0 * SUM(sold_out) / SUM(meals_wanted), 1)    AS sold_out_pct
FROM v_session_day
WHERE has_booking_data = 1
GROUP BY session_id, session_name, weekday_no, weekday_name
ORDER BY session_id, weekday_no;
