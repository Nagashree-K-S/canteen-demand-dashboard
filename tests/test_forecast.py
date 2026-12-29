import numpy as np
import pandas as pd
import pytest

from canteen import config as cfg
from canteen import forecast as fc
from canteen.pipeline import forecast_inputs


@pytest.fixture(scope="module")
def inputs(paths):
    return forecast_inputs(paths)


@pytest.fixture(scope="module")
def features(inputs):
    daily, _, _, calendar = inputs
    return fc.build_features(daily, calendar)


@pytest.fixture(scope="module")
def result(inputs):
    return fc.run_forecast(*inputs)


@pytest.mark.parametrize("week", ["2026-07-06", "2026-10-19", "2026-12-21"])
def test_forecast_cannot_see_the_future(inputs, features, week):
    """Scramble everything from the forecast week onwards: the forecast must not change."""
    daily, _, _, calendar = inputs
    week = pd.Timestamp(week)
    scrambled = daily.copy()
    later = scrambled["date"] >= week
    scrambled.loc[later, "meals_wanted"] = np.random.default_rng(1).integers(1, 5000, later.sum())
    before = fc.predict_week(features, week)["forecast"]
    after = fc.predict_week(fc.build_features(scrambled, calendar), week)["forecast"]
    np.testing.assert_array_equal(before, after)


def test_baseline_is_the_last_open_same_weekday(inputs, result):
    daily = inputs[0].set_index(["date", "session_id"])["meals_wanted"]
    base = result.backtest[result.backtest["method"] == fc.BASELINE]
    for row in base.sample(60, random_state=0).itertuples():
        day = row.date - pd.Timedelta(days=7)
        while (day, row.session_id) not in daily.index:
            day -= pd.Timedelta(days=7)
        assert row.forecast == daily[day, row.session_id]


def test_periods_do_not_overlap(result):
    ends = result.backtest.groupby("period")["date"].agg(["min", "max"])
    assert ends.loc["Validation", "max"] < cfg.TEST_START <= ends.loc["Test", "min"]
    weeks = result.backtest.groupby("period")["week_start"].nunique()
    assert weeks.to_dict() == {"Test": cfg.TEST_WEEKS, "Validation": cfg.VALIDATION_WEEKS}


def test_wape_by_hand():
    assert fc.wape(pd.Series([100, 50]), pd.Series([90, 65])) == pytest.approx(25 / 150)


def _decision_for(result, challenger_error: float) -> dict:
    """Replace real forecasts with ones that miss by a known amount."""
    fake = result.backtest.copy()
    noise = np.random.default_rng(3).choice([-1, 1], len(fake))
    miss = np.where(fake["method"] == fc.BASELINE, 0.10, challenger_error)
    fake["forecast"] = fake["actual"] * (1 + noise * miss)
    return fc.decide(fake, fc.score(fake))


def test_simple_estimate_is_used_when_it_wins(result):
    decision = _decision_for(result, challenger_error=0.15)
    assert not decision["challenger_beats_baseline"]
    assert decision["chosen_method"] == fc.BASELINE


def test_better_method_is_used_when_it_wins(result):
    decision = _decision_for(result, challenger_error=0.05)
    assert decision["chosen_method"] != fc.BASELINE


def test_next_week_skips_closed_days(result):
    days = set(result.next_week["date"].dt.strftime("%Y-%m-%d"))
    assert "2027-01-01" not in days and "2027-01-03" not in days
    assert len(days) == 5
    assert (result.next_week["low"] < result.next_week["forecast"]).all()
    assert (result.next_week["forecast"] < result.next_week["high"]).all()


def test_dish_forecasts_add_up_to_the_session(result):
    dishes = result.item_plan.groupby(["date", "session_id"])["forecast"].sum()
    sessions = result.next_week.set_index(["date", "session_id"])["forecast"]
    pd.testing.assert_series_equal(dishes, sessions.sort_index(), check_names=False)


def test_policy_arithmetic():
    items = pd.DataFrame({"f": [10.0, 10.0], "wanted": [8, 13], "unit_cost_inr": [50, 20]})
    out = fc.simulate_policy(items, "f", 0.10)
    assert out["portions_prepared"] == 22
    assert out["leftover"] == 3 and out["leftover_cost_inr"] == 150
    assert out["sold_out_pct"] == pytest.approx(2 / 21)
