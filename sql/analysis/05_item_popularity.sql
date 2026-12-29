-- Which dishes are most wanted? Per day on the menu, so weekly specials compare fairly.
WITH wanted AS (
    SELECT item_id, COUNT(*) AS days_on_menu, SUM(meals_wanted) AS meals_wanted, SUM(sold_out) AS sold_out
    FROM v_item_day
    GROUP BY item_id
),
made AS (
    SELECT item_id, SUM(portions_prepared) AS prepared, SUM(portions_prepared - portions_served) AS leftover
    FROM fact_production
    GROUP BY item_id
)
SELECT
    s.session_name,
    i.item_name,
    w.days_on_menu,
    w.meals_wanted,
    ROUND(1.0 * w.meals_wanted / w.days_on_menu, 1)               AS wanted_per_menu_day,
    RANK() OVER (
        PARTITION BY i.session_id ORDER BY 1.0 * w.meals_wanted / w.days_on_menu DESC
    )                                                             AS rank_in_session,
    ROUND(100.0 * w.sold_out / w.meals_wanted, 1)                 AS sold_out_pct,
    ROUND(100.0 * m.leftover / m.prepared, 1)                     AS leftover_pct,
    ROUND(m.leftover * i.unit_cost_inr, 0)                        AS leftover_cost_inr
FROM wanted AS w
JOIN dim_item AS i USING (item_id)
JOIN dim_session AS s USING (session_id)
JOIN made AS m USING (item_id)
ORDER BY i.session_id, rank_in_session;
