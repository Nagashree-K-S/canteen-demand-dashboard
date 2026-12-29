"""Write the plain-language reports. Every number is read from the results, never typed in."""

from __future__ import annotations

import json

import pandas as pd

from canteen import config as cfg
from canteen.forecast import BASELINE


def _load(paths: cfg.Paths) -> dict:
    tables = {f.stem: pd.read_csv(f) for f in paths.tables.glob("*.csv")}
    tables["decision"] = json.loads(
        (paths.tables / "forecast_decision.json").read_text(encoding="utf-8")
    )
    return tables


def lakh(value: float) -> str:
    return f"₹{value / 1e5:.1f} lakh"


def policy_row(policy: pd.DataFrame, name: str, buffer: float | None = None) -> pd.Series:
    rows = policy[(policy["period"] == "Test") & (policy["policy"] == name)]
    if buffer is not None:
        rows = rows[(rows["buffer"] - buffer).abs() < 1e-9]
    return rows.iloc[0]


def verdict(decision: dict) -> str:
    base, new = decision["test_wape_baseline"], decision["test_wape_challenger"]
    if decision["challenger_beats_baseline"]:
        return (
            f"The forecast won. On {decision['test_weeks']} weeks it had not seen, it missed by "
            f'{new:.1%} of meals, compared with {base:.1%} for "same day last week". '
            f"The {decision['chosen_method'].lower()} forecast is the one used."
        )
    return (
        f'The simple estimate won. On {decision["test_weeks"]} unseen weeks, "same day last week" '
        f"missed by {base:.1%} of meals and the best alternative ({decision['challenger'].lower()}) "
        f"missed by {new:.1%}, which is not a dependable improvement. The simple estimate is the "
        "one used."
    )


def plain_verdict(decision: dict) -> str:
    base, new = decision["test_wape_baseline"], decision["test_wape_challenger"]
    if decision["challenger_beats_baseline"]:
        return (
            f"On {decision['test_weeks']} weeks it had not seen, the forecast was off by about "
            f"{new * 100:.0f} meals in every 100. Simply repeating the same day last week was off "
            f"by about {base * 100:.0f}."
        )
    return (
        f"On {decision['test_weeks']} unseen weeks, nothing we tried was dependably better than "
        f"repeating the same day last week, which was off by about {base * 100:.0f} meals in every "
        "100. So that is what the forecast uses."
    )


def manager_summary(t: dict) -> str:
    d, kpi = t["decision"], t["01_headline_kpis"].iloc[0]
    buffer = d["recommended_buffer"]
    plan = policy_row(t["buffer_tradeoff"], "Forecast", buffer)
    kitchen = policy_row(t["buffer_tradeoff"], "What the kitchen did")
    special = t["08_special_days"].set_index("day_type")
    beside = special.loc["Day beside a holiday"]
    events = special.loc["Event day"]
    shows = t["06_no_shows"].set_index("days_booked_ahead")["no_show_pct"]
    week = t["next_week_forecast"].copy()
    names = cfg.SESSIONS.set_index("session_id")["session_name"]
    week["session"] = week["session_id"].map(names)
    grid = week.pivot_table(index="date", columns="session", values="forecast")
    lines = [
        f"| {pd.Timestamp(day):%a %d %b} | "
        + " | ".join(f"{row[s]:.0f}" for s in names)
        + f" | {row.sum():.0f} |"
        for day, row in grid.iterrows()
    ]
    food = plan["portions_prepared"] / kitchen["portions_prepared"] - 1
    amount = "the same amount of food" if abs(food) < 0.01 else f"{food:+.0%} food"
    return f"""# How many meals should we cook?

*A summary for the canteen manager. The data is generated for a portfolio project, so the numbers
are examples of what the method shows, not facts about a real canteen.*

## The short answer

**Cook the forecast plus {buffer:.0%}.** Tested on the last {d["test_weeks"]} weeks, cooking
{amount} as the kitchen did would have meant:

| | What the kitchen did | Forecast plus {buffer:.0%} |
|---|---:|---:|
| Portions left over | {kitchen["leftover"]:,.0f} | {plan["leftover"]:,.0f} |
| Share of cooked food left over | {kitchen["leftover_pct"]:.1%} | {plan["leftover_pct"]:.1%} |
| People who found their dish sold out | {kitchen["sold_out_pct"]:.1%} | {plan["sold_out_pct"]:.1%} |
| Cost of leftovers | {lakh(kitchen["leftover_cost_inr"])} | {lakh(plan["leftover_cost_inr"])} |

The saving comes from cooking the right dishes on the right days, not from cooking less.

## Next week

Expected number of people, before the extra {buffer:.0%}. The canteen is closed on New Year's Day.

| Day | Breakfast | Lunch | Dinner | Total |
|---|---:|---:|---:|---:|
{chr(10).join(lines)}

The Excel planning sheet turns this into portions for each dish.

## What we found in two years of bookings

- **We waste and run out at the same time.** {kpi["leftover_pct_of_prepared"]:.0f}% of cooked
  portions were left over ({lakh(kpi["leftover_cost_inr"])} in two years), yet
  {kpi["sold_out_pct_of_wanted"]:.0f}% of people found their dish sold out.
- **Days beside a holiday are the biggest waste.** About {-beside["demand_vs_usual_pct"]:.0f}% fewer
  people come, but the kitchen cooks as usual, so {beside["leftover_pct"]:.0f}% of the food is left.
- **Event days run short.** Demand is about {events["demand_vs_usual_pct"]:.0f}% higher and
  {events["sold_out_pct"]:.0f}% of people find their dish sold out.
- **Early bookings are less reliable.** {shows.loc[2]:.1f}% of people who book two days ahead do not
  turn up, compared with {shows.loc[0]:.1f}% who book on the day.

## What to do

1. Use the planning sheet each week, and keep the {buffer:.0%} buffer for the first month.
2. Check the calendar every Friday. Cook less beside a holiday and more on event days.
3. Send a reminder to people who booked two days ahead.
4. Fill in the leftover log. It shows whether the forecast is still working.

## How far to trust it

{plain_verdict(d)} It cannot foresee surprises such as a flood or an unannounced group of visitors. If
you know something the calendar does not, add it under "Extra guests expected" in the sheet.
"""


def forecast_report(t: dict) -> str:
    d, scores = t["decision"], t["forecast_scores"]
    overall = scores[scores["session"] == "All sessions"].pivot_table(
        index="method", columns="period", values="wape"
    )
    order = overall.sort_values("Test", ascending=False)
    rows = [
        f"| {m}{' **(used)**' if m == d['chosen_method'] else ''} | {r['Validation']:.1%} | "
        f"{r['Test']:.1%} |"
        for m, r in order.iterrows()
    ]
    picks = scores[
        (scores["period"] == "Test") & scores["method"].isin([BASELINE, d["challenger"]])
    ]
    split = picks.pivot_table(index="session", columns="method", values=["wape", "bias_pct"])
    by_session = [
        f"| {s} | {split.loc[s, ('wape', BASELINE)]:.1%} | "
        f"{split.loc[s, ('wape', d['challenger'])]:.1%} | "
        f"{split.loc[s, ('bias_pct', d['challenger'])]:+.1%} |"
        for s in [*cfg.SESSIONS["session_name"], "All sessions"]
    ]
    return f"""# Forecast test report

*Written by the pipeline (`canteen report`). Generated data.*

## Result

{verdict(d)}

The improvement is {(d["test_wape_baseline"] - d["test_wape_challenger"]) * 100:.1f} percentage
points, with a 95% range of {d["improvement_points_low"] * 100:.1f} to
{d["improvement_points_high"] * 100:.1f} points (whole weeks resampled 5,000 times).

## Error by method

Error is the total number of meals missed, over or under, divided by total meals wanted (WAPE).

| Method | Validation weeks | Test weeks |
|---|---:|---:|
{chr(10).join(rows)}

The method was picked on the validation weeks ({cfg.VALIDATION_START:%d %b %Y} to
{cfg.TEST_START - pd.Timedelta(days=1):%d %b %Y}). The test weeks
({cfg.TEST_START:%d %b %Y} to {cfg.END_DATE:%d %b %Y}) played no part in that choice.

## Test error by session

| Session | {BASELINE} | {d["challenger"]} | Bias |
|---|---:|---:|---:|
{chr(10).join(by_session)}

Smaller sittings are harder to predict in percentage terms. Bias shows whether the forecast runs
high (+) or low (-) overall.

## Range

The 80% range contained the real number on {d["test_range_coverage"]:.0%} of test sittings.

![Forecast error](figures/forecast_error.png)
![Forecast by week](figures/forecast_weeks.png)
![Buffer trade-off](figures/buffer_tradeoff.png)
"""


def write_all(paths: cfg.Paths) -> None:
    tables = _load(paths)
    for name, text in (
        ("manager_summary", manager_summary(tables)),
        ("forecast_report", forecast_report(tables)),
    ):
        (paths.reports / f"{name}.md").write_text(text, encoding="utf-8")
