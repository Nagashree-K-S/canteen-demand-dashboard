"""Weekly demand forecast, tested against "same day last week" on weeks it has not seen.

Every forecast for a week uses only bookings from before that week's Monday, plus things the
canteen really knows in advance: the calendar, announced events and the menu.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from threadpoolctl import threadpool_limits

from canteen import config as cfg

BASELINE = "Same day last week"
METHODS = (BASELINE, "Four-week average", "Ridge regression", "Gradient boosting")
FEATURES = [
    "is_bridge_day",
    "is_event",
    "log_lag1_vs_mean4",
    "momentum",
    "season_sin",
    "season_cos",
    "is_monday",
    "is_friday",
    "is_saturday",
]
BUFFERS = np.round(np.arange(0.0, 0.41, 0.01), 2)


@dataclass
class ForecastResult:
    backtest: pd.DataFrame
    scores: pd.DataFrame
    decision: dict
    next_week: pd.DataFrame
    item_plan: pd.DataFrame
    policy: pd.DataFrame


def build_features(daily: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """One row per open day and session with features known before the week starts.

    daily: date, session_id, meals_wanted, for days with booking data only.
    """
    grid = calendar.loc[calendar["is_open"] == 1].merge(cfg.SESSIONS[["session_id"]], how="cross")
    known = daily[["date", "session_id", "meals_wanted"]]
    df = grid.merge(known, on=["date", "session_id"], how="left")
    df["is_event"] = df["event_name"].notna().astype(int)
    df["is_normal"] = ((df["is_event"] == 0) & (df["is_bridge_day"] == 0)).astype(int)
    df = df.sort_values(["session_id", "weekday_no", "date"]).reset_index(drop=True)

    # Same-weekday history. The previous same weekday always falls in an earlier week.
    lag1, lag1_normal, mean4 = [], [], []
    for _, group in df.groupby(["session_id", "weekday_no"], sort=False):
        seen: list[float] = []
        seen_normal: list[float] = []
        for wanted, normal in zip(group["meals_wanted"], group["is_normal"], strict=True):
            lag1.append(seen[-1] if seen else np.nan)
            lag1_normal.append(seen_normal[-1] if seen_normal else np.nan)
            mean4.append(np.mean(seen_normal[-4:]) if seen_normal else np.nan)
            if not np.isnan(wanted):
                seen.append(wanted)
                if normal:
                    seen_normal.append(wanted)
    df["lag1"], df["lag1_normal"], df["mean4"] = lag1, lag1_normal, mean4

    # Momentum: how the latest normal days compared with their own four-week averages.
    df["ratio"] = (df["meals_wanted"] / df["mean4"]).where(df["is_normal"] == 1)
    momentum = {}
    for session_id, group in df.dropna(subset=["ratio"]).groupby("session_id"):
        group = group.sort_values("date")
        for week in df["week_start"].unique():
            recent = group.loc[group["date"] < week, "ratio"].tail(6)
            momentum[session_id, week] = recent.mean() if len(recent) else 1.0
    keys = zip(df["session_id"], df["week_start"], strict=True)
    df["momentum"] = np.log([momentum[key] for key in keys])

    df["log_lag1_vs_mean4"] = np.log(df["lag1_normal"] / df["mean4"])
    angle = 2 * np.pi * df["date"].dt.dayofyear / 365.25
    df["season_sin"], df["season_cos"] = np.sin(angle), np.cos(angle)
    for number, name in ((0, "monday"), (4, "friday"), (5, "saturday")):
        df[f"is_{name}"] = (df["weekday_no"] == number).astype(int)
    return df.sort_values(["date", "session_id"]).reset_index(drop=True)


def predict_week(features: pd.DataFrame, week: pd.Timestamp) -> pd.DataFrame:
    """Forecast one week with every method, training only on earlier weeks."""
    target = features[features["week_start"] == week].copy()
    train = features[(features["week_start"] < week)].dropna(subset=["meals_wanted", *FEATURES])

    # Both models learn how far demand departs from the four-week average, not its raw size,
    # so growth in headcount does not make old weeks misleading.
    y = np.log(train["meals_wanted"] / train["mean4"])
    ridge = Ridge(alpha=1.0).fit(train[FEATURES], y)
    trees = HistGradientBoostingRegressor(
        max_iter=120, learning_rate=0.05, max_leaf_nodes=8, min_samples_leaf=25, random_state=0
    ).fit(train[FEATURES], y, sample_weight=train["mean4"])

    target[METHODS[0]] = target["lag1"]
    target[METHODS[1]] = target["mean4"]
    target[METHODS[2]] = target["mean4"] * np.exp(ridge.predict(target[FEATURES]))
    target[METHODS[3]] = target["mean4"] * np.exp(trees.predict(target[FEATURES]))
    keep = ["date", "week_start", "session_id", "meals_wanted"]
    long = target.melt(id_vars=keep, value_vars=METHODS, var_name="method", value_name="forecast")
    return long.rename(columns={"meals_wanted": "actual"})


def backtest(features: pd.DataFrame) -> pd.DataFrame:
    weeks = pd.date_range(cfg.VALIDATION_START, cfg.END_DATE, freq="W-MON")
    # The training sets are small: one thread is about twice as fast as sharing work between four.
    with threadpool_limits(1):
        parts = [predict_week(features, week) for week in weeks]
    out = pd.concat(parts, ignore_index=True)
    out["period"] = np.where(out["date"] >= cfg.TEST_START, "Test", "Validation")
    return out.dropna(subset=["actual"]).reset_index(drop=True)


def wape(actual: pd.Series, forecast: pd.Series) -> float:
    """Weighted absolute percentage error: total misses divided by total meals wanted."""
    return float((actual - forecast).abs().sum() / actual.sum())


def score(results: pd.DataFrame) -> pd.DataFrame:
    names = cfg.SESSIONS.set_index("session_id")["session_name"]
    rows = []
    for (period, method), group in results.groupby(["period", "method"]):
        parts = {"All sessions": group}
        parts |= {names[sid]: part for sid, part in group.groupby("session_id")}
        for label, part in parts.items():
            error = part["forecast"] - part["actual"]
            rows.append(
                {
                    "period": period,
                    "method": method,
                    "session": label,
                    "sittings": len(part),
                    "wape": wape(part["actual"], part["forecast"]),
                    "mae_meals": error.abs().mean(),
                    "bias_pct": error.sum() / part["actual"].sum(),
                }
            )
    return pd.DataFrame(rows)


def improvement_interval(
    results: pd.DataFrame, challenger: str, draws: int = 5000
) -> tuple[float, float]:
    """95% bootstrap range for (baseline error - challenger error), resampling whole weeks."""
    frame = results.assign(miss=(results["forecast"] - results["actual"]).abs())
    miss = frame.pivot_table(index="week_start", columns="method", values="miss", aggfunc="sum")
    one = frame[frame["method"] == BASELINE]
    actual = one.groupby("week_start")["actual"].sum().reindex(miss.index).to_numpy()
    gain = (miss[BASELINE] - miss[challenger]).to_numpy()
    pick = np.random.default_rng(0).integers(0, len(gain), size=(draws, len(gain)))
    low, high = np.percentile(gain[pick].sum(axis=1) / actual[pick].sum(axis=1), [2.5, 97.5])
    return float(low), float(high)


def decide(results: pd.DataFrame, scores: pd.DataFrame) -> dict:
    """Pick a challenger on validation weeks, then use it only if it beats the baseline on test."""
    overall = scores[scores["session"] == "All sessions"].set_index(["period", "method"])["wape"]
    others = [m for m in METHODS if m != BASELINE]
    challenger = min(others, key=lambda m: overall["Validation", m])
    test = results[results["period"] == "Test"]
    low, high = improvement_interval(test, challenger)
    wins = bool(low > 0)
    return {
        "baseline": BASELINE,
        "challenger": challenger,
        "chosen_method": challenger if wins else BASELINE,
        "challenger_beats_baseline": wins,
        "test_wape_baseline": float(overall["Test", BASELINE]),
        "test_wape_challenger": float(overall["Test", challenger]),
        "improvement_points_low": low,
        "improvement_points_high": high,
        "test_weeks": int(test["week_start"].nunique()),
        "test_start": f"{cfg.TEST_START:%Y-%m-%d}",
        "test_end": f"{cfg.END_DATE:%Y-%m-%d}",
    }


def add_range(frame: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """80% range from the spread of past forecast misses in the same session."""
    ratio = history["actual"] / history["forecast"]
    spread = ratio.groupby(history["session_id"]).quantile([0.1, 0.9]).unstack()  # noqa: PD010
    out = frame.copy()
    out["low"] = out["forecast"] * out["session_id"].map(spread[0.1])
    out["high"] = out["forecast"] * out["session_id"].map(spread[0.9])
    return out


def item_forecasts(
    session_forecast: pd.DataFrame, item_day: pd.DataFrame, calendar: pd.DataFrame
) -> pd.DataFrame:
    """Split session forecasts into dishes using the last four same-weekday menus.

    Also returns last week's count for each dish, which is the kitchen's simple rule.
    """
    known = item_day[item_day["item_id"] != cfg.UNKNOWN_ITEM].merge(
        calendar[["date", "weekday_no"]], on="date"
    )
    wide = {
        key: group.pivot_table(index="date", columns="item_id", values="wanted", aggfunc="sum")
        for key, group in known.groupby(["session_id", "weekday_no"])
    }
    rows = []
    for row in session_forecast.itertuples():
        history = wide[row.session_id, row.date.weekday()]
        history = history[history.index < row.week_start].tail(4).fillna(0)
        share = history.sum() / history.to_numpy().sum()
        for item_id, part in share.items():
            last = history[item_id].iloc[-1]
            rows.append((row.date, row.session_id, item_id, row.forecast * part, last))
    columns = ["date", "session_id", "item_id", "forecast", "last_week"]
    return pd.DataFrame(rows, columns=columns)


def simulate_policy(items: pd.DataFrame, forecast_column: str, buffer: float) -> dict:
    """What would have been left over, and sold out, had the kitchen cooked this much?"""
    cooked = np.ceil(items[forecast_column] * (1 + buffer) - 1e-9)
    leftover = (cooked - items["wanted"]).clip(lower=0)
    short = (items["wanted"] - cooked).clip(lower=0)
    return {
        "buffer": buffer,
        "portions_prepared": cooked.sum(),
        "leftover": leftover.sum(),
        "leftover_pct": leftover.sum() / cooked.sum(),
        "sold_out_pct": short.sum() / items["wanted"].sum(),
        "leftover_cost_inr": (leftover * items["unit_cost_inr"]).sum(),
    }


def policy_table(
    chosen: pd.DataFrame, item_day: pd.DataFrame, production: pd.DataFrame, calendar: pd.DataFrame
) -> tuple[pd.DataFrame, float]:
    """Leftover and sold-out trade-off by buffer; the buffer is chosen on validation weeks."""
    items = item_forecasts(chosen, item_day, calendar)
    items = items.merge(item_day, on=["date", "session_id", "item_id"])
    items = items.merge(cfg.ITEMS[["item_id", "unit_cost_inr"]], on="item_id")
    items["period"] = np.where(items["date"] >= cfg.TEST_START, "Test", "Validation")

    rows = []
    for period, part in items.groupby("period"):
        for label, column in (("Forecast", "forecast"), (BASELINE, "last_week")):
            for buffer in BUFFERS:
                result = simulate_policy(part, column, float(buffer))
                rows.append({"period": period, "policy": label, **result})
        cooked = part.merge(production, on=["date", "session_id", "item_id"])
        cooked["actual_prep"] = cooked["portions_prepared"]
        result = simulate_policy(cooked, "actual_prep", 0.0)
        rows.append({"period": period, "policy": "What the kitchen did", **result, "buffer": None})
    table = pd.DataFrame(rows)

    valid = table[(table["period"] == "Validation") & (table["policy"] == "Forecast")]
    enough = valid[valid["sold_out_pct"] <= cfg.MAX_SOLD_OUT_SHARE]
    buffer = float(enough["buffer"].min()) if len(enough) else float(BUFFERS[-1])
    return table, buffer


def run_forecast(
    daily: pd.DataFrame, item_day: pd.DataFrame, production: pd.DataFrame, calendar: pd.DataFrame
) -> ForecastResult:
    features = build_features(daily, calendar)
    results = backtest(features)
    scores = score(results)
    decision = decide(results, scores)
    method = decision["chosen_method"]

    chosen = results[results["method"] == method]
    validation = chosen[chosen["period"] == "Validation"]
    test = add_range(chosen[chosen["period"] == "Test"], validation)
    decision["test_range_coverage"] = float(
        test["actual"].between(test["low"], test["high"]).mean()
    )

    policy, buffer = policy_table(chosen, item_day, production, calendar)
    decision["recommended_buffer"] = buffer

    next_week = predict_week(features, cfg.NEXT_WEEK_START)
    baseline = next_week[next_week["method"] == BASELINE].set_index(["date", "session_id"])
    next_week = next_week[next_week["method"] == method]
    next_week = add_range(next_week, chosen).drop(columns="actual").reset_index(drop=True)
    pairs = pd.MultiIndex.from_frame(next_week[["date", "session_id"]])
    next_week["same_day_last_week"] = baseline["forecast"].reindex(pairs).to_numpy()

    plan = item_forecasts(next_week, item_day, calendar)
    plan["buffer"] = buffer
    plan["recommended"] = np.ceil(plan["forecast"] * (1 + buffer) - 1e-9).astype(int)
    return ForecastResult(results, scores, decision, next_week, plan, policy)
