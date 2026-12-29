-- Shared definitions. Every report uses these, so "meals wanted" means one thing everywhere.
--   meals_wanted = Collected + Sold out   (people who came for a meal, whether or not they got it)
--   leftover     = portions_prepared - portions_served

CREATE VIEW v_session_day AS
WITH bookings AS (
    SELECT
        service_date,
        session_id,
        COUNT(*)                                      AS bookings,
        SUM(status = 'Cancelled')                     AS cancelled,
        SUM(status = 'No-show')                       AS no_shows,
        SUM(status = 'Collected')                     AS collected,
        SUM(status = 'Sold out')                      AS sold_out,
        SUM(status IN ('Collected', 'Sold out'))      AS meals_wanted
    FROM fact_booking
    GROUP BY service_date, session_id
),
production AS (
    SELECT
        p.service_date,
        p.session_id,
        SUM(p.portions_prepared)                                            AS prepared,
        SUM(p.portions_served)                                              AS served,
        SUM(p.portions_prepared - p.portions_served)                        AS leftover,
        SUM((p.portions_prepared - p.portions_served) * i.unit_cost_inr)    AS leftover_cost_inr,
        SUM((p.portions_prepared - p.portions_served) * i.portion_kg)       AS leftover_kg
    FROM fact_production AS p
    JOIN dim_item AS i USING (item_id)
    GROUP BY p.service_date, p.session_id
)
SELECT
    d.date AS service_date,
    s.session_id,
    s.session_name,
    d.weekday_no,
    d.weekday_name,
    d.week_start,
    d.month_start,
    d.event_name,
    d.is_bridge_day,
    d.has_booking_data,
    b.bookings,
    b.cancelled,
    b.no_shows,
    b.collected,
    b.sold_out,
    b.meals_wanted,          -- NULL (unknown), not 0, on days when the booking export was lost
    p.prepared,
    p.served,
    p.leftover,
    p.leftover_cost_inr,
    p.leftover_kg
FROM dim_date AS d
CROSS JOIN dim_session AS s
JOIN production AS p ON p.service_date = d.date AND p.session_id = s.session_id
LEFT JOIN bookings AS b ON b.service_date = d.date AND b.session_id = s.session_id
WHERE d.is_open = 1;

CREATE VIEW v_item_day AS
SELECT
    service_date,
    session_id,
    item_id,
    SUM(status IN ('Collected', 'Sold out')) AS meals_wanted,
    SUM(status = 'Sold out')                 AS sold_out
FROM fact_booking
GROUP BY service_date, session_id, item_id;
