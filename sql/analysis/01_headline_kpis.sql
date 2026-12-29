-- What are the headline numbers for the two years?
SELECT
    COUNT(DISTINCT service_date)                               AS open_days,
    SUM(bookings)                                              AS bookings,
    SUM(meals_wanted)                                          AS meals_wanted,
    SUM(prepared)                                              AS portions_prepared,
    SUM(served)                                                AS portions_served,
    SUM(leftover)                                              AS portions_leftover,
    ROUND(100.0 * SUM(leftover) / SUM(prepared), 1)            AS leftover_pct_of_prepared,
    ROUND(SUM(leftover_cost_inr), 0)                           AS leftover_cost_inr,
    ROUND(100.0 * SUM(sold_out) / SUM(meals_wanted), 1)        AS sold_out_pct_of_wanted,
    ROUND(100.0 * SUM(no_shows) / SUM(bookings), 1)            AS no_show_pct_of_bookings,
    ROUND(100.0 * SUM(cancelled) / SUM(bookings), 1)           AS cancelled_pct_of_bookings
FROM v_session_day;
