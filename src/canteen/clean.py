"""Clean the booking export: repair what can be repaired, reject the rest with a reason."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from canteen import config as cfg

VALID_STATUS = {"Collected", "No-show", "Cancelled", "Sold out"}


@dataclass
class CleanResult:
    bookings: pd.DataFrame
    rejected: pd.DataFrame
    repairs: pd.DataFrame


def _parse_dates(text: pd.Series) -> pd.Series:
    """Two known formats: ISO, and dd/mm/yyyy from the counter kiosk. Nothing is guessed."""
    iso = pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")
    return iso.fillna(pd.to_datetime(text, format="%d/%m/%Y", errors="coerce"))


def clean_bookings(raw: pd.DataFrame, calendar: pd.DataFrame) -> CleanResult:
    df = raw.copy()
    session_ids = cfg.SESSIONS.set_index("session_name")["session_id"]
    tidy_session = df["session"].str.strip().str.title()
    stamp = "%Y-%m-%d %H:%M:%S"

    out = pd.DataFrame(
        {
            "booking_id": df["booking_id"],
            "service_date": _parse_dates(df["service_date"]),
            "session_id": tidy_session.map(session_ids),
            "item_id": df["item_id"],
            "customer_id": df["customer_id"].astype("string").fillna("Unknown"),
            "channel": df["channel"],
            "booked_at": pd.to_datetime(df["booked_at"], format=stamp, errors="coerce"),
            "status": df["status"],
            "collected_at": pd.to_datetime(df["collected_at"], format=stamp, errors="coerce"),
        }
    )
    open_days = calendar.loc[calendar["is_open"] == 1, "date"]
    end_of_day = out["service_date"] + pd.Timedelta(days=1)

    # First matching reason wins, so each rejected row has exactly one reason.
    checks = [
        ("Duplicate booking ID", out["booking_id"].duplicated(keep="first")),
        ("Unreadable service date", out["service_date"].isna()),
        ("Unknown session", out["session_id"].isna()),
        ("Unknown status", ~out["status"].isin(VALID_STATUS)),
        ("Canteen closed on service date", ~out["service_date"].isin(open_days)),
        (
            "Booked after the service date",
            out["booked_at"].isna() | (out["booked_at"] >= end_of_day),
        ),
    ]
    reason = pd.Series(pd.NA, index=out.index, dtype="string")
    for label, failed in checks:
        reason = reason.mask(failed & reason.isna(), label)

    keep = reason.isna()
    rejected = raw[~keep].assign(reason=reason[~keep]).reset_index(drop=True)

    # A meal with a lost dish code was still eaten, so it stays in the demand count.
    bad_item = ~out["item_id"].isin(cfg.ITEMS["item_id"])
    repairs = pd.DataFrame(
        [
            ("Service date in dd/mm/yyyy", (df["service_date"].str.contains("/") & keep).sum()),
            ("Session name tidied", ((df["session"] != tidy_session) & keep).sum()),
            ("Missing or invalid dish set to Unknown", (bad_item & keep).sum()),
            ("Missing customer set to Unknown", (df["customer_id"].isna() & keep).sum()),
            (
                "Collected but no time recorded (left blank)",
                ((out["status"] == "Collected") & out["collected_at"].isna() & keep).sum(),
            ),
        ],
        columns=["repair", "rows"],
    )
    out["item_id"] = out["item_id"].mask(bad_item, cfg.UNKNOWN_ITEM)
    out = out[keep].reset_index(drop=True)
    out["session_id"] = out["session_id"].astype(int)
    return CleanResult(out, rejected, repairs)


def read_raw(paths: cfg.Paths) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    raw = pd.read_csv(paths.raw / "bookings.csv", dtype="string")
    prod = pd.read_csv(paths.raw / "production_log.csv", parse_dates=["service_date"])
    cal = pd.read_csv(paths.raw / "calendar.csv", parse_dates=["date", "week_start", "month_start"])
    return raw, prod, cal
