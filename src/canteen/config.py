"""Single source of truth for paths, dates and business assumptions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Paths:
    """Every folder the pipeline reads or writes. Tests pass a temporary root."""

    root: Path = ROOT

    @property
    def raw(self) -> Path:
        return self.root / "data" / "raw"

    @property
    def processed(self) -> Path:
        return self.root / "data" / "processed"

    @property
    def database(self) -> Path:
        return self.root / "data" / "canteen.db"

    @property
    def reports(self) -> Path:
        return self.root / "reports"

    @property
    def tables(self) -> Path:
        return self.reports / "tables"

    @property
    def figures(self) -> Path:
        return self.reports / "figures"

    @property
    def excel(self) -> Path:
        return self.root / "excel"

    def ensure(self) -> Paths:
        for folder in (self.raw, self.processed, self.tables, self.figures, self.excel):
            folder.mkdir(parents=True, exist_ok=True)
        return self


SQL_DIR = ROOT / "sql"

SEED = 20241230

# 104 whole weeks, Monday to Sunday, so every weekday appears equally often.
START_DATE = pd.Timestamp("2024-12-30")
END_DATE = pd.Timestamp("2026-12-27")
NEXT_WEEK_START = END_DATE + pd.Timedelta(days=1)
NEXT_WEEK_END = END_DATE + pd.Timedelta(days=7)

# Time-ordered split. Methods are compared on the validation weeks; the test weeks are scored once.
VALIDATION_WEEKS = 26
TEST_WEEKS = 26
TEST_START = NEXT_WEEK_START - pd.Timedelta(weeks=TEST_WEEKS)
VALIDATION_START = TEST_START - pd.Timedelta(weeks=VALIDATION_WEEKS)

# Buffer rule: cook just enough extra that at most this share of people find their dish sold out.
MAX_SOLD_OUT_SHARE = 0.05

SESSIONS = pd.DataFrame(
    [
        (1, "Breakfast", "07:30", "10:00"),
        (2, "Lunch", "12:00", "14:30"),
        (3, "Dinner", "19:00", "21:00"),
    ],
    columns=["session_id", "session_name", "opens_at", "closes_at"],
)

# serve_day: 0 = Monday ... 5 = Saturday; blank means the item is on the menu every open day.
# Costs (INR) and portion weights (kg) are invented, plausible values.
ITEMS = pd.DataFrame(
    [
        ("I01", "Idli sambar", 1, "Veg", None, 28, 0.30, 1.30),
        ("I02", "Masala dosa", 1, "Veg", None, 35, 0.28, 1.15),
        ("I03", "Poha", 1, "Veg", None, 22, 0.22, 0.70),
        ("I04", "Bread omelette", 1, "Egg", None, 32, 0.20, 0.85),
        ("I05", "Veg thali", 2, "Veg", None, 62, 0.55, 1.35),
        ("I06", "Chicken curry meal", 2, "Non-veg", None, 88, 0.55, 1.00),
        ("I07", "Curd rice", 2, "Veg", None, 38, 0.40, 0.55),
        ("I08", "Rajma chawal", 2, "Veg", 0, 52, 0.45, 0.80),
        ("I09", "Veg pulao", 2, "Veg", 1, 48, 0.42, 0.70),
        ("I10", "Chicken biryani", 2, "Non-veg", 2, 96, 0.50, 1.90),
        ("I11", "Paneer butter masala meal", 2, "Veg", 3, 84, 0.50, 1.25),
        ("I12", "Fish curry meal", 2, "Non-veg", 4, 92, 0.52, 0.75),
        ("I13", "Lemon rice", 2, "Veg", 5, 36, 0.40, 0.65),
        ("I14", "Chapati and dal", 3, "Veg", None, 45, 0.42, 1.20),
        ("I15", "Egg curry rice", 3, "Egg", None, 58, 0.48, 0.90),
        ("I16", "Veg fried rice", 3, "Veg", None, 50, 0.42, 0.90),
    ],
    columns=[
        "item_id",
        "item_name",
        "session_id",
        "diet",
        "serve_day",
        "unit_cost_inr",
        "portion_kg",
        "popularity",
    ],
)
UNKNOWN_ITEM = "I00"

# Holiday list of a fictional office, modelled on common Indian holidays. The canteen is closed.
HOLIDAYS = {
    "2025-01-01": "New Year's Day",
    "2025-01-14": "Makar Sankranti",
    "2025-03-14": "Holi",
    "2025-03-31": "Eid al-Fitr",
    "2025-04-18": "Good Friday",
    "2025-05-01": "Labour Day",
    "2025-08-15": "Independence Day",
    "2025-08-27": "Ganesh Chaturthi",
    "2025-10-01": "Ayudha Puja",
    "2025-10-02": "Gandhi Jayanti",
    "2025-10-20": "Diwali",
    "2025-10-22": "Diwali (Balipadyami)",
    "2025-11-01": "Kannada Rajyotsava",
    "2025-12-25": "Christmas Day",
    "2026-01-01": "New Year's Day",
    "2026-01-14": "Makar Sankranti",
    "2026-01-26": "Republic Day",
    "2026-03-04": "Holi",
    "2026-03-19": "Ugadi",
    "2026-04-03": "Good Friday",
    "2026-05-01": "Labour Day",
    "2026-05-27": "Eid al-Adha",
    "2026-08-15": "Independence Day",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali (Balipadyami)",
    "2026-12-25": "Christmas Day",
    "2027-01-01": "New Year's Day",
}

# Announced well in advance, so a forecast is allowed to know about them.
EVENTS = {
    "2025-02-20": "Founders' Day",
    "2025-06-12": "All-hands meeting",
    "2025-09-18": "Supplier fair",
    "2025-12-11": "Year-end lunch",
    "2026-02-20": "Founders' Day",
    "2026-06-11": "All-hands meeting",
    "2026-09-17": "Supplier fair",
    "2026-12-10": "Year-end lunch",
}

# Days on which the booking export was lost. Demand is unknown on these days, not zero.
OUTAGE_DAYS = ("2025-09-09", "2026-03-11", "2026-08-19")
