import pandas as pd

from canteen import clean
from canteen import config as cfg


def make(**changes) -> pd.DataFrame:
    row = {
        "booking_id": "B1",
        "service_date": "2025-01-06",
        "session": "Lunch",
        "item_id": "I05",
        "customer_id": "7",
        "channel": "App",
        "booked_at": "2025-01-05 10:00:00",
        "status": "Collected",
        "collected_at": "2025-01-06 13:00:00",
    }
    return pd.DataFrame([row | changes], dtype="string")


def reason(calendar, **changes) -> str | None:
    rejected = clean.clean_bookings(make(**changes), calendar).rejected
    return rejected["reason"].iloc[0] if len(rejected) else None


def test_every_row_is_kept_or_rejected_with_one_reason(raw, cleaned):
    assert len(raw) == len(cleaned.bookings) + len(cleaned.rejected)
    assert cleaned.rejected["reason"].notna().all()
    assert cleaned.bookings["booking_id"].is_unique


def test_reject_reasons(calendar):
    assert reason(calendar) is None
    assert reason(calendar, service_date="2025-01-05") == "Canteen closed on service date"
    assert reason(calendar, service_date="06-Jan") == "Unreadable service date"
    assert reason(calendar, session="Brunch") == "Unknown session"
    assert reason(calendar, status="Maybe") == "Unknown status"
    late = "2025-01-08 10:00:00"
    assert reason(calendar, booked_at=late) == "Booked after the service date"


def test_duplicate_keeps_the_first_copy(calendar):
    result = clean.clean_bookings(pd.concat([make(), make()], ignore_index=True), calendar)
    assert len(result.bookings) == 1
    assert result.rejected["reason"].tolist() == ["Duplicate booking ID"]


def test_repairs(calendar):
    # 3 February and 2 March 2025 differ, so this also proves the day comes first.
    messy = make(
        service_date="03/02/2025", session=" LUNCH ", item_id="I99", booked_at="2025-02-02 09:00:00"
    )
    messy["customer_id"] = pd.NA
    fixed = clean.clean_bookings(messy, calendar).bookings.iloc[0]
    assert fixed["service_date"] == pd.Timestamp("2025-02-03")
    assert fixed["session_id"] == 2
    assert fixed["item_id"] == cfg.UNKNOWN_ITEM
    assert fixed["customer_id"] == "Unknown"
