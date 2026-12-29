import pandas as pd
import pytest

from canteen import config as cfg
from canteen import warehouse


@pytest.fixture(scope="module")
def analysis(paths):
    return warehouse.run_analysis(paths)


def test_no_broken_links_between_tables(paths):
    assert warehouse.query(paths, "PRAGMA foreign_key_check").empty


def test_sql_matches_pandas(paths, cleaned):
    sql = warehouse.query(
        paths,
        "SELECT service_date, session_id, meals_wanted, bookings FROM v_session_day "
        "WHERE has_booking_data = 1",
        parse_dates=["service_date"],
    ).set_index(["service_date", "session_id"])
    book = cleaned.bookings
    wanted = book["status"].isin(["Collected", "Sold out"])
    expected = book.assign(wanted=wanted).groupby(["service_date", "session_id"])["wanted"]
    joined = sql.join(expected.agg(["sum", "size"]), how="outer")
    assert (joined["meals_wanted"] == joined["sum"]).all()
    assert (joined["bookings"] == joined["size"]).all()


def test_lost_days_are_unknown_not_zero(paths):
    lost = warehouse.query(
        paths, "SELECT service_date, meals_wanted FROM v_session_day WHERE has_booking_data = 0"
    )
    assert set(lost["service_date"]) == set(cfg.OUTAGE_DAYS)
    assert lost["meals_wanted"].isna().all()


def test_every_analysis_returns_rows(analysis):
    assert len(analysis) == 9
    assert all(len(table) for table in analysis.values())


def test_headline_shares_add_up(analysis):
    kpi = analysis["01_headline_kpis"].iloc[0]
    assert kpi["portions_prepared"] - kpi["portions_served"] == kpi["portions_leftover"]
    share = analysis["04_busy_times"].groupby("session_name")["pct_of_session"].sum()
    assert share.between(99.5, 100.5).all()


def test_chart_titles_are_still_true(analysis):
    """Chart titles state findings in words, so check the data still supports them."""
    month = analysis["03_monthly_trend"].assign(
        date=lambda d: pd.to_datetime(d["month_start"]), year=lambda d: d["month_start"].str[:4]
    )
    full = month[month["open_days"] >= 10]
    lowest = full.loc[full.groupby("year")["meals_wanted_per_day"].idxmin(), "date"]
    assert set(lowest.dt.month) == {5}
    by_year = full.groupby("year")["meals_wanted_per_day"].mean()
    assert by_year["2026"] > by_year["2025"]

    day = analysis["02_weekday_pattern"]
    top = day.loc[day["avg_meals_wanted"].idxmax()]
    assert (top["session_name"], top["weekday_name"]) == ("Lunch", "Wednesday")
    totals = day.groupby("weekday_name")["avg_meals_wanted"].sum()
    assert totals["Saturday"] < totals.drop("Saturday").mean() / 2

    lunch = analysis["04_busy_times"].query("session_name == 'Lunch'").set_index("slot_start")
    assert 38 <= lunch.loc[["12:45", "13:00"], "pct_of_session"].sum() <= 42
    items = analysis["05_item_popularity"]
    assert items.loc[items["wanted_per_menu_day"].idxmax(), "item_name"] == "Chicken biryani"
