import pandas as pd
import pytest

from canteen import config as cfg
from canteen import generate


@pytest.fixture(scope="module")
def simulated():
    return generate.simulate()


def test_same_seed_gives_same_data(simulated):
    again = generate.simulate()
    for first, second in zip(simulated, again, strict=True):
        pd.testing.assert_frame_equal(first, second)


def test_two_full_years_and_no_bookings_when_closed(simulated):
    book, _, cal = simulated
    assert (cfg.END_DATE - cfg.START_DATE).days + 1 == 104 * 7
    open_days = set(cal.loc[cal["is_open"] == 1, "date"])
    assert set(book["service_date"]) <= open_days


def test_kitchen_never_serves_more_than_it_cooked(simulated):
    book, prod, _ = simulated
    assert (prod["portions_served"] <= prod["portions_prepared"]).all()
    collected = book[book["status"] == "Collected"]
    assert len(collected) == prod["portions_served"].sum()


def test_sold_out_only_when_the_dish_is_finished(simulated):
    book, prod, _ = simulated
    keys = ["service_date", "session_id", "item_id"]
    sold_out = book.loc[book["status"] == "Sold out", keys].drop_duplicates()
    merged = sold_out.merge(prod, on=keys)
    assert (merged["portions_served"] == merged["portions_prepared"]).all()


def test_one_customer_books_a_sitting_once(simulated):
    book, _, _ = simulated
    assert not book.duplicated(["service_date", "session_id", "customer_id"]).any()
