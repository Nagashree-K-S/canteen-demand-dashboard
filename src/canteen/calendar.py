"""Working calendar shared by the generator, the warehouse and the forecast."""

from __future__ import annotations

import pandas as pd

from canteen import config as cfg


def build_calendar(
    start: pd.Timestamp = cfg.START_DATE,
    end: pd.Timestamp = cfg.NEXT_WEEK_END,
) -> pd.DataFrame:
    """One row per day, including the week being forecast."""
    dates = pd.date_range(start, end, freq="D")
    cal = pd.DataFrame({"date": dates})
    key = cal["date"].dt.strftime("%Y-%m-%d")
    cal["weekday_no"] = cal["date"].dt.weekday
    cal["weekday_name"] = cal["date"].dt.day_name()
    cal["week_start"] = cal["date"] - pd.to_timedelta(cal["weekday_no"], unit="D")
    cal["year"] = cal["date"].dt.year
    cal["month_no"] = cal["date"].dt.month
    cal["month_start"] = cal["date"].dt.to_period("M").dt.to_timestamp()
    cal["holiday_name"] = key.map(cfg.HOLIDAYS)
    cal["event_name"] = key.map(cfg.EVENTS)
    cal["is_open"] = ((cal["weekday_no"] < 6) & cal["holiday_name"].isna()).astype(int)
    cal["is_bridge_day"] = _bridge_days(cal)
    cal["has_booking_data"] = (~key.isin(cfg.OUTAGE_DAYS) & (cal["date"] <= cfg.END_DATE)).astype(
        int
    )
    return cal


def _bridge_days(cal: pd.DataFrame) -> pd.Series:
    """Open days next to a weekday holiday, when people tend to extend their leave."""
    holidays = pd.to_datetime(list(cfg.HOLIDAYS))
    holidays = holidays[holidays.weekday < 6]
    one = pd.Timedelta(days=1)
    neighbours = set(holidays - one) | set(holidays + one)
    return (cal["date"].isin(neighbours) & (cal["is_open"] == 1)).astype(int)
