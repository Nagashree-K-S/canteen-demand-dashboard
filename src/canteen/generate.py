"""Generate two years of canteen bookings and kitchen production records.

The data is invented. The generator deliberately includes day-to-day randomness, surprises the
calendar does not announce, and data-entry faults, so that later steps have real work to do.
Parameters live here and in config.py; docs/data_dictionary.md describes them in plain words.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from canteen import config as cfg
from canteen.calendar import build_calendar

BASE_MEALS = {1: 112.0, 2: 285.0, 3: 74.0}
WEEKDAY_FACTOR = {
    1: [0.93, 1.06, 1.08, 1.05, 0.90, 0.42],
    2: [0.95, 1.06, 1.16, 1.07, 0.86, 0.38],
    3: [1.00, 1.05, 1.05, 1.04, 0.82, 0.30],
}
# January ... December: summer leave, a monsoon bump, and a quiet December.
MONTH_FACTOR = [1.00, 1.02, 1.01, 0.95, 0.90, 0.98, 1.05, 1.06, 1.03, 0.98, 1.00, 0.93]
# Unannounced surprises. They are not in the calendar, so no method can see them coming.
SURPRISES = {
    "2025-07-23": 0.52,  # flooding, most people stayed home
    "2025-11-13": 1.38,  # visiting delegation
    "2026-04-22": 1.32,  # visiting delegation
    "2026-07-28": 0.50,  # flooding
    "2026-11-18": 1.30,  # visiting delegation
}
BRIDGE_FACTOR = 0.74
EVENT_FACTOR = 1.33
NEW_JOINERS_DATE = pd.Timestamp("2026-07-06")
CUSTOMER_POOL = 760

APP_SHARE = 0.78
CANCEL_RATE = 0.045
NO_SHOW_BY_LEAD = np.array([0.045, 0.085, 0.140])  # booked same day, 1 day, 2 days ahead
LEAD_SHARE = np.array([0.45, 0.38, 0.17])
KITCHEN_BUFFER = 0.08

PEAK = {1: ("08:45", 32), 2: ("13:00", 30), 3: ("19:50", 27)}  # centre and spread in minutes


def _minutes(clock: str) -> int:
    hours, minutes = clock.split(":")
    return int(hours) * 60 + int(minutes)


def expected_demand(cal: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Underlying number of bookings per open day and session, before random counting noise."""
    n_weeks = cal["week_start"].nunique()
    drift = np.zeros(n_weeks)
    for week in range(1, n_weeks):
        drift[week] = 0.75 * drift[week - 1] + rng.normal(0, 0.022)

    open_days = cal[(cal["is_open"] == 1) & (cal["date"] <= cfg.END_DATE)]
    rows = []
    for day in open_days.itertuples():
        week = (day.week_start - cfg.START_DATE).days // 7
        level = (1 + 0.0009 * week) * (1.06 if day.date >= NEW_JOINERS_DATE else 1.0)
        level *= MONTH_FACTOR[day.month_no - 1] * np.exp(drift[week])
        level *= BRIDGE_FACTOR if day.is_bridge_day else 1.0
        level *= EVENT_FACTOR if isinstance(day.event_name, str) else 1.0
        level *= SURPRISES.get(f"{day.date:%Y-%m-%d}", 1.0)
        day_shock = rng.normal(0, 0.045)
        for session_id, base in BASE_MEALS.items():
            shock = np.exp(day_shock + rng.normal(0, 0.035))
            mean = base * WEEKDAY_FACTOR[session_id][day.weekday_no] * level * shock
            rows.append((day.date, day.weekday_no, session_id, mean))
    return pd.DataFrame(rows, columns=["date", "weekday_no", "session_id", "mean_bookings"])


def _menu(session_id: int, weekday_no: int) -> pd.DataFrame:
    items = cfg.ITEMS[cfg.ITEMS["session_id"] == session_id]
    return items[items["serve_day"].isna() | (items["serve_day"] == weekday_no)]


def _round_up_5(value: float) -> int:
    return int(np.ceil(value / 5.0) * 5)


def simulate(seed: int = cfg.SEED) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return clean bookings, kitchen production, and the calendar."""
    rng = np.random.default_rng(seed)
    cal = build_calendar()
    demand = expected_demand(cal, rng)
    last_wanted: dict[tuple[int, str], int] = {}
    bookings: list[pd.DataFrame] = []
    production: list[tuple] = []

    for slot in demand.itertuples():
        menu = _menu(slot.session_id, slot.weekday_no)
        weights = menu["popularity"].to_numpy() * np.exp(rng.normal(0, 0.10, len(menu)))
        n = min(int(rng.poisson(slot.mean_bookings)), CUSTOMER_POOL)

        item = rng.choice(menu["item_id"].to_numpy(), size=n, p=weights / weights.sum())
        customer = rng.permutation(CUSTOMER_POOL)[:n] + 1
        is_app = rng.random(n) < APP_SHARE
        lead = np.where(is_app, rng.choice(3, size=n, p=LEAD_SHARE), 0)
        cancelled = is_app & (rng.random(n) < CANCEL_RATE)
        no_show = is_app & ~cancelled & (rng.random(n) < NO_SHOW_BY_LEAD[lead])

        opens = _minutes(cfg.SESSIONS.loc[slot.session_id - 1, "opens_at"])
        closes = _minutes(cfg.SESSIONS.loc[slot.session_id - 1, "closes_at"])
        centre, spread = PEAK[slot.session_id]
        arrival = np.clip(rng.normal(_minutes(centre), spread, n), opens, closes - 1)
        arrival_s = (arrival * 60).astype(int)

        status = np.where(cancelled, "Cancelled", np.where(no_show, "No-show", "Collected"))
        status = status.astype(object)
        for item_id in menu["item_id"]:
            wants = np.flatnonzero((item == item_id) & (status == "Collected"))
            # The kitchen repeats last week's same-weekday count for the dish plus a buffer.
            key = (slot.weekday_no, item_id)
            guess = last_wanted.get(key)
            if guess is None:
                share = weights[menu["item_id"].to_numpy() == item_id][0] / weights.sum()
                guess = slot.mean_bookings * share * 0.92
            prepared = _round_up_5(guess * (1 + KITCHEN_BUFFER) * rng.normal(1, 0.05))
            if len(wants) > prepared:
                late = wants[np.argsort(arrival_s[wants], kind="stable")][prepared:]
                status[late] = "Sold out"
            served = min(len(wants), prepared)
            production.append((slot.date, slot.session_id, item_id, prepared, served))
            last_wanted[key] = len(wants)

        midnight = slot.date
        arrived_at = midnight + pd.to_timedelta(arrival_s, unit="s")
        same_day_gap = rng.uniform(30, 150, n)
        ahead_minutes = np.where(lead == 0, same_day_gap, lead * 1440 + rng.uniform(-240, 240, n))
        booked_at = arrived_at - pd.to_timedelta((ahead_minutes * 60).astype(int), unit="s")
        booked_at = booked_at.where(is_app, arrived_at)
        bookings.append(
            pd.DataFrame(
                {
                    "service_date": midnight,
                    "session_id": slot.session_id,
                    "item_id": item,
                    "customer_id": customer,
                    "channel": np.where(is_app, "App", "Counter"),
                    "booked_at": booked_at,
                    "status": status,
                    "collected_at": pd.Series(arrived_at).where(status == "Collected"),
                }
            )
        )

    book = pd.concat(bookings, ignore_index=True)
    book = book.sort_values(["service_date", "session_id", "booked_at"], kind="stable")
    book = book.reset_index(drop=True)
    book.insert(0, "booking_id", [f"B{i:07d}" for i in range(1, len(book) + 1)])
    prod = pd.DataFrame(
        production,
        columns=["service_date", "session_id", "item_id", "portions_prepared", "portions_served"],
    )
    return book, prod, cal


def add_faults(book: pd.DataFrame, seed: int = cfg.SEED + 1) -> pd.DataFrame:
    """Turn clean bookings into a realistic messy export. Everything becomes text."""
    rng = np.random.default_rng(seed)
    raw = book[~book["service_date"].isin(pd.to_datetime(list(cfg.OUTAGE_DAYS)))].copy()
    raw = raw.reset_index(drop=True)
    names = cfg.SESSIONS.set_index("session_id")["session_name"]
    raw["session"] = raw["session_id"].map(names)
    n = len(raw)

    def pick(rate: float) -> np.ndarray:
        return rng.random(n) < rate

    iso_date = raw["service_date"].dt.strftime("%Y-%m-%d")
    kiosk_date = raw["service_date"].dt.strftime("%d/%m/%Y")
    raw["service_date"] = iso_date.where(~pick(0.02), kiosk_date)
    booked = raw["booked_at"].where(~pick(0.0005), raw["booked_at"] + pd.Timedelta(days=30))
    raw["booked_at"] = booked.dt.strftime("%Y-%m-%d %H:%M:%S")
    raw["collected_at"] = raw["collected_at"].where(~pick(0.003)).dt.strftime("%Y-%m-%d %H:%M:%S")
    raw["session"] = raw["session"].where(~pick(0.02), raw["session"].str.upper())
    raw["session"] = raw["session"].where(~pick(0.01), " " + raw["session"] + " ")
    raw["item_id"] = raw["item_id"].where(~pick(0.0025), None).where(~pick(0.001), "I99")
    raw["customer_id"] = raw["customer_id"].astype("Int64").astype("string")
    raw["customer_id"] = raw["customer_id"].where(~pick(0.005))

    duplicates = raw[pick(0.004)]
    tests = raw.sample(40, random_state=seed).copy()
    sundays = pd.date_range(cfg.START_DATE, cfg.END_DATE, freq="W-SUN").strftime("%Y-%m-%d")
    tests["service_date"] = rng.choice(sundays, len(tests))
    tests["booked_at"] = tests["service_date"] + " 09:00:00"
    tests["collected_at"] = None
    tests["booking_id"] = [f"TEST{i:03d}" for i in range(len(tests))]

    columns = [
        "booking_id",
        "service_date",
        "session",
        "item_id",
        "customer_id",
        "channel",
        "booked_at",
        "status",
        "collected_at",
    ]
    return pd.concat([raw, duplicates, tests], ignore_index=True)[columns]


def run(paths: cfg.Paths) -> dict[str, int]:
    paths.ensure()
    book, prod, cal = simulate()
    raw = add_faults(book)
    raw.to_csv(paths.raw / "bookings.csv", index=False)
    prod.to_csv(paths.raw / "production_log.csv", index=False)
    cal.to_csv(paths.raw / "calendar.csv", index=False)
    cfg.ITEMS.drop(columns="popularity").to_csv(paths.raw / "menu_items.csv", index=False)
    return {"raw_booking_rows": len(raw), "production_rows": len(prod), "calendar_days": len(cal)}
