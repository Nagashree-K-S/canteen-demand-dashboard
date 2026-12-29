-- Do people who book further ahead fail to turn up more often? App bookings only.
SELECT
    CAST(julianday(service_date) - julianday(date(booked_at)) AS INTEGER)  AS days_booked_ahead,
    COUNT(*)                                                               AS bookings,
    SUM(status = 'No-show')                                                AS no_shows,
    ROUND(100.0 * SUM(status = 'No-show') / COUNT(*), 1)                   AS no_show_pct
FROM fact_booking
WHERE channel = 'App' AND status <> 'Cancelled'
GROUP BY days_booked_ahead
ORDER BY days_booked_ahead;
