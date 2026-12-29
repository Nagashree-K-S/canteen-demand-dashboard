"""The end-to-end run, one function per step."""

from __future__ import annotations

import json
import time

import pandas as pd

from canteen import charts, clean, excel, forecast, generate, powerbi, report, warehouse
from canteen import config as cfg


def step_generate(paths: cfg.Paths) -> None:
    print("  ", generate.run(paths))


def step_load(paths: cfg.Paths) -> None:
    raw, production, calendar = clean.read_raw(paths)
    result = clean.clean_bookings(raw, calendar)
    warehouse.load(paths, result.bookings, production, calendar, result.rejected)
    result.rejected.to_csv(paths.tables / "rejected_rows.csv", index=False)
    result.repairs.to_csv(paths.tables / "repairs.csv", index=False)
    kept, dropped = len(result.bookings), len(result.rejected)
    if kept + dropped != len(raw):
        raise ValueError(f"{len(raw)} rows read but {kept} kept and {dropped} rejected")
    print(f"   {len(raw):,} rows read = {kept:,} kept + {dropped:,} rejected")


def step_analyse(paths: cfg.Paths) -> None:
    print(f"   {len(warehouse.run_analysis(paths))} SQL analyses saved")


def forecast_inputs(
    paths: cfg.Paths,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    daily = warehouse.query(
        paths,
        "SELECT service_date AS date, session_id, meals_wanted FROM v_session_day "
        "WHERE has_booking_data = 1",
        parse_dates=["date"],
    )
    items = warehouse.query(
        paths,
        "SELECT service_date AS date, session_id, item_id, meals_wanted AS wanted FROM v_item_day",
        parse_dates=["date"],
    )
    production = warehouse.query(
        paths,
        "SELECT service_date AS date, session_id, item_id, portions_prepared FROM fact_production",
        parse_dates=["date"],
    )
    calendar = warehouse.query(
        paths, "SELECT * FROM dim_date", parse_dates=["date", "week_start", "month_start"]
    )
    return daily, items, production, calendar


def step_forecast(paths: cfg.Paths) -> None:
    result = forecast.run_forecast(*forecast_inputs(paths))
    method = result.decision["chosen_method"]

    columns = ["date", "session_id", "period", "method", "is_chosen", "forecast", "actual"]
    past = result.backtest.assign(is_chosen=(result.backtest["method"] == method).astype(int))
    ahead = result.next_week.assign(period="Next week", is_chosen=1, actual=None)
    table = pd.concat(
        [past[columns], ahead[[*columns, "low", "high"]].astype({"actual": "float"})],
        ignore_index=True,
    )
    plan = result.item_plan.sort_values(["date", "session_id", "item_id"]).copy()
    line = plan.groupby("date").cumcount() + 1
    plan.insert(0, "plan_key", plan["date"].dt.strftime("%Y%m%d").astype(int) * 100 + line)
    plan["last_week"] = plan["last_week"].astype(int)
    warehouse.load_forecast(paths, table, plan)

    result.scores.to_csv(paths.tables / "forecast_scores.csv", index=False)
    result.policy.to_csv(paths.tables / "buffer_tradeoff.csv", index=False)
    result.next_week.to_csv(paths.tables / "next_week_forecast.csv", index=False)
    (paths.tables / "forecast_decision.json").write_text(
        json.dumps(result.decision, indent=2), encoding="utf-8"
    )
    print(
        f"   Test error: {method} chosen; baseline {result.decision['test_wape_baseline']:.1%}, "
        f"challenger {result.decision['test_wape_challenger']:.1%}"
    )


def step_export(paths: cfg.Paths) -> None:
    warehouse.export(paths)
    print(f"   Star schema written to {paths.processed}")


def step_report(paths: cfg.Paths) -> None:
    charts.draw_all(paths)
    report.write_all(paths)
    print(f"   Charts and reports written to {paths.reports}")


def step_excel(paths: cfg.Paths) -> None:
    print(f"   {excel.build(paths)}")


def step_verify(paths: cfg.Paths) -> None:
    if not powerbi.can_run_excel():
        print("   skipped: this check needs Windows with Excel")
        return
    table = powerbi.reconcile(paths)
    print(f"   {int(table['agrees'].sum())} of {len(table)} totals agree across SQL, Excel and DAX")
    if not table["agrees"].all():
        raise ValueError(f"Totals differ, see {paths.reports / 'reconciliation.md'}")


STEPS = {
    "generate": step_generate,
    "load": step_load,
    "analyse": step_analyse,
    "forecast": step_forecast,
    "export": step_export,
    "report": step_report,
    "excel": step_excel,
    "verify": step_verify,
}


def run(names: list[str], paths: cfg.Paths | None = None) -> None:
    paths = (paths or cfg.Paths()).ensure()
    for name in names:
        started = time.perf_counter()
        print(f"[{name}]")
        STEPS[name](paths)
        print(f"   done in {time.perf_counter() - started:.1f}s")
