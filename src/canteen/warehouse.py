"""Load cleaned data into SQLite, run the analysis queries, and export the reporting tables."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

import pandas as pd

from canteen import config as cfg

EXPORTS = (
    "dim_date",
    "dim_session",
    "dim_item",
    "fact_booking",
    "fact_production",
    "fact_forecast",
    "fact_item_plan",
)

# Totals worked out in SQL. Excel and Power BI must reproduce them from the row-level files.
CONTROL_SQL = """
SELECT 'Bookings' AS measure, session_id, COUNT(*) AS value FROM fact_booking GROUP BY session_id
UNION ALL
SELECT 'Meals wanted', session_id, SUM(status IN ('Collected', 'Sold out'))
FROM fact_booking GROUP BY session_id
UNION ALL
SELECT status, session_id, COUNT(*) FROM fact_booking GROUP BY status, session_id
UNION ALL
SELECT 'Portions prepared', session_id, SUM(portions_prepared)
FROM fact_production GROUP BY session_id
UNION ALL
SELECT 'Portions served', session_id, SUM(portions_served)
FROM fact_production GROUP BY session_id
UNION ALL
SELECT 'Leftover portions', session_id, SUM(portions_prepared - portions_served)
FROM fact_production GROUP BY session_id
UNION ALL
SELECT 'Leftover cost (INR)', p.session_id,
       SUM((p.portions_prepared - p.portions_served) * i.unit_cost_inr)
FROM fact_production AS p JOIN dim_item AS i USING (item_id) GROUP BY p.session_id
UNION ALL
SELECT 'Recommended portions', session_id, SUM(recommended) FROM fact_item_plan GROUP BY session_id
ORDER BY measure, session_id
"""


@contextmanager
def connect(paths: cfg.Paths) -> Iterator[sqlite3.Connection]:
    con = sqlite3.connect(paths.database)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        yield con
        con.commit()
    finally:
        con.close()


def _as_text(df: pd.DataFrame) -> pd.DataFrame:
    """SQLite has no date type, so dates are stored as ISO text."""
    out = df.copy()
    for name in out.select_dtypes("datetime").columns:
        has_time = (out[name].dropna().dt.normalize() != out[name].dropna()).any()
        out[name] = out[name].dt.strftime("%Y-%m-%d %H:%M:%S" if has_time else "%Y-%m-%d")
    return out


def load(
    paths: cfg.Paths,
    bookings: pd.DataFrame,
    production: pd.DataFrame,
    calendar: pd.DataFrame,
    rejected: pd.DataFrame,
) -> None:
    items = cfg.ITEMS.drop(columns="popularity")
    unknown = pd.DataFrame(
        [(cfg.UNKNOWN_ITEM, "Unknown dish", None, "Unknown", None, 0.0, 0.0)],
        columns=items.columns,
    )
    rows = {
        "dim_date": calendar,
        "dim_session": cfg.SESSIONS,
        "dim_item": pd.DataFrame(unknown.to_dict("records") + items.to_dict("records")),
        "fact_booking": bookings,
        "fact_production": production,
        "rejected_booking": rejected,
    }
    with connect(paths) as con:
        con.executescript((cfg.SQL_DIR / "01_schema.sql").read_text(encoding="utf-8"))
        for table, frame in rows.items():
            _as_text(frame).to_sql(table, con, if_exists="append", index=False)
        con.executescript((cfg.SQL_DIR / "02_views.sql").read_text(encoding="utf-8"))


def query(paths: cfg.Paths, sql: str, **kwargs) -> pd.DataFrame:
    with connect(paths) as con:
        return pd.read_sql_query(sql, con, **kwargs)


def load_forecast(paths: cfg.Paths, forecast: pd.DataFrame, item_plan: pd.DataFrame) -> None:
    with connect(paths) as con:
        for table, frame in (("fact_forecast", forecast), ("fact_item_plan", item_plan)):
            con.execute(f"DELETE FROM {table}")
            _as_text(frame).to_sql(table, con, if_exists="append", index=False)


def run_analysis(paths: cfg.Paths) -> dict[str, pd.DataFrame]:
    """Run every file in sql/analysis and save each result as a CSV table."""
    results = {}
    with connect(paths) as con:
        for file in sorted((cfg.SQL_DIR / "analysis").glob("*.sql")):
            results[file.stem] = pd.read_sql_query(file.read_text(encoding="utf-8"), con)
            results[file.stem].to_csv(paths.tables / f"{file.stem}.csv", index=False)
    return results


def export(paths: cfg.Paths) -> None:
    """CSV copies of the star schema: the only files Excel and Power BI read."""
    with connect(paths) as con:
        for table in EXPORTS:
            frame = pd.read_sql_query(f"SELECT * FROM {table}", con)
            if "serve_day" in frame:
                frame["serve_day"] = frame["serve_day"].astype("Int64")
            if "session_id" in frame:
                frame["session_id"] = frame["session_id"].astype("Int64")
            frame.to_csv(paths.processed / f"{table}.csv", index=False)
        control = pd.read_sql_query(CONTROL_SQL, con)
        control.to_csv(paths.processed / "control_totals.csv", index=False)
