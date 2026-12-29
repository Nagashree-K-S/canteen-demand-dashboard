"""Report charts. One blue for the subject, grey for context; each title states the finding."""

from __future__ import annotations

import json

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from canteen import config as cfg
from canteen import warehouse
from canteen.forecast import BASELINE

BLUE, ORANGE = "#257de0", "#f47230"
CONTEXT, INK, MUTED, GRID, AXIS = "#c2c2c2", "#191919", "#666666", "#e7e7e7", "#c2c2c2"

STYLE = {
    "font.family": ["Segoe UI", "DejaVu Sans"],
    "font.size": 10,
    "text.color": INK,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": MUTED,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "lines.linewidth": 2,
    "lines.solid_capstyle": "round",
}


def _heading(fig: plt.Figure, title: str, subtitle: str) -> None:
    height = fig.get_figheight()
    fig.text(0.02, 1 - 0.12 / height, title, ha="left", va="top", fontsize=13, weight="bold")
    fig.text(0.02, 1 - 0.42 / height, subtitle, ha="left", va="top", fontsize=10, color=MUTED)
    fig.text(0.02, 0.06 / height, "Generated data, not a real canteen.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.2 / height, 1, 1 - 0.68 / height))


def _save(fig: plt.Figure, paths: cfg.Paths, name: str) -> None:
    fig.savefig(paths.figures / f"{name}.png", dpi=150, facecolor="white")
    plt.close(fig)


def _table(paths: cfg.Paths, name: str, **kwargs) -> pd.DataFrame:
    return pd.read_csv(paths.tables / f"{name}.csv", **kwargs)


def monthly_trend(paths: cfg.Paths) -> None:
    df = _table(paths, "03_monthly_trend", parse_dates=["month_start"])
    df = df[df["open_days"] >= 10]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.plot(df["month_start"], df["meals_wanted_per_day"], color=BLUE)
    for pick in (df["meals_wanted_per_day"].idxmin(), df["meals_wanted_per_day"].idxmax()):
        row = df.loc[pick]
        ax.plot(row["month_start"], row["meals_wanted_per_day"], "o", ms=8, color=BLUE, mec="white")
        up = row["meals_wanted_per_day"] > df["meals_wanted_per_day"].mean()
        ax.annotate(
            f"{row['month_start']:%b %Y}: {row['meals_wanted_per_day']:.0f}",
            (row["month_start"], row["meals_wanted_per_day"]),
            xytext=(0, 10 if up else -18),
            textcoords="offset points",
            ha="center",
        )
    ax.set_ylim(0, df["meals_wanted_per_day"].max() * 1.15)
    ax.xaxis.set_major_formatter(mpl.dates.DateFormatter("%b %y"))
    ax.grid(axis="y")
    _heading(
        fig, "Demand dips every May, and 2026 ran higher than 2025", "Meals wanted per open day"
    )
    _save(fig, paths, "monthly_trend")


def weekday_pattern(paths: cfg.Paths) -> None:
    df = _table(paths, "02_weekday_pattern")
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.6), sharey=True)
    for ax, (name, part) in zip(axes, df.groupby("session_name", sort=False), strict=True):
        bars = ax.bar(part["weekday_name"].str[:3], part["avg_meals_wanted"], width=0.6, color=BLUE)
        ax.bar_label(bars, fmt="%.0f", padding=2, fontsize=9)
        ax.set_title(name, loc="left", fontsize=10)
        ax.set_yticks([])
    _heading(
        fig,
        "Wednesday lunch is the busiest sitting; Saturday is under half a normal day",
        "Average meals wanted per sitting, leaving out events and days beside a holiday",
    )
    _save(fig, paths, "weekday_pattern")


def busy_times(paths: cfg.Paths) -> None:
    df = _table(paths, "04_busy_times")
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.6), sharey=True)
    for ax, (name, part) in zip(axes, df.groupby("session_name", sort=False), strict=True):
        positions = range(len(part))
        ax.bar(positions, part["meals_per_day"], width=0.75, color=BLUE)
        ax.set_xticks(list(positions)[::2], part["slot_start"].iloc[::2], fontsize=8)
        ax.set_title(name, loc="left", fontsize=10)
        ax.grid(axis="y")
        top = part["meals_per_day"].to_numpy().argmax()
        ax.annotate(
            f"{part['slot_start'].iloc[top]}",
            (top, part["meals_per_day"].iloc[top]),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            fontsize=9,
        )
    _heading(
        fig,
        "Four in ten lunches are collected between 12:45 and 13:15",
        "Meals collected per open day in each 15-minute slot; the busiest slot is labelled",
    )
    _save(fig, paths, "busy_times")


def item_popularity(paths: cfg.Paths) -> None:
    df = _table(paths, "05_item_popularity").sort_values("wanted_per_menu_day")
    fig, ax = plt.subplots(figsize=(8, 5.4))
    bars = ax.barh(
        df["item_name"] + " (" + df["session_name"].str.lower() + ")",
        df["wanted_per_menu_day"],
        height=0.6,
        color=BLUE,
    )
    ax.bar_label(bars, fmt="%.0f", padding=4, fontsize=9)
    ax.set_xticks([])
    ax.tick_params(axis="y", labelcolor=INK)
    ax.spines["bottom"].set_visible(False)
    _heading(
        fig,
        "Chicken biryani draws the most people on any day it is served",
        "Meals wanted per day on the menu",
    )
    _save(fig, paths, "item_popularity")


def forecast_error(paths: cfg.Paths) -> None:
    decision = json.loads((paths.tables / "forecast_decision.json").read_text(encoding="utf-8"))
    df = _table(paths, "forecast_scores")
    df = df[(df["period"] == "Test") & (df["session"] == "All sessions")]
    df = df.sort_values("wape", ascending=False)
    fig, ax = plt.subplots(figsize=(8, 2.9))
    colours = [BLUE if m == decision["chosen_method"] else CONTEXT for m in df["method"]]
    bars = ax.barh(df["method"], df["wape"] * 100, height=0.55, color=colours)
    ax.bar_label(bars, fmt="%.1f%%", padding=4)
    ax.set_xticks([])
    ax.tick_params(axis="y", labelcolor=INK)
    ax.spines["bottom"].set_visible(False)
    verdict = (
        "The chosen forecast misses by less than the simple estimate"
        if decision["challenger_beats_baseline"]
        else "The simple estimate holds up, so it is the forecast used"
    )
    _heading(
        fig,
        verdict,
        f"Meals missed as a share of meals wanted, {decision['test_weeks']} unseen weeks "
        "(blue = method used)",
    )
    _save(fig, paths, "forecast_error")


def forecast_weeks(paths: cfg.Paths) -> None:
    df = warehouse.query(
        paths,
        """
        SELECT d.week_start, f.method, f.is_chosen, SUM(f.forecast) AS forecast,
               SUM(f.actual) AS actual, COUNT(DISTINCT f.date) AS days
        FROM fact_forecast AS f JOIN dim_date AS d USING (date)
        WHERE f.period = 'Test' AND (f.is_chosen = 1 OR f.method = ?)
        GROUP BY d.week_start, f.method
        """,
        params=(BASELINE,),
        parse_dates=["week_start"],
    )
    chosen = df[df["is_chosen"] == 1]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.plot(chosen["week_start"], chosen["actual"] / chosen["days"], color=CONTEXT, lw=2.5)
    ax.plot(chosen["week_start"], chosen["forecast"] / chosen["days"], color=BLUE)
    ax.legend(["Actual", "Forecast"], frameon=False, loc="lower left", ncols=2)
    ax.set_ylim(0)
    ax.xaxis.set_major_formatter(mpl.dates.DateFormatter("%d %b"))
    ax.grid(axis="y")
    _heading(
        fig,
        "The forecast follows the level of demand, but not one-off surprises",
        "Meals wanted per open day, by week, test period",
    )
    _save(fig, paths, "forecast_weeks")


def buffer_tradeoff(paths: cfg.Paths) -> None:
    decision = json.loads((paths.tables / "forecast_decision.json").read_text(encoding="utf-8"))
    df = _table(paths, "buffer_tradeoff")
    df = df[df["period"] == "Test"]
    fig, ax = plt.subplots(figsize=(8, 4.4))
    for policy, colour in (("Forecast", BLUE), (BASELINE, ORANGE)):
        part = df[(df["policy"] == policy) & (df["buffer"] <= 0.3)]
        x, y = part["sold_out_pct"] * 100, part["leftover_pct"] * 100
        ax.plot(x, y, color=colour)
        ax.annotate(policy, (x.iloc[0], y.iloc[0]), xytext=(8, -4), textcoords="offset points")
    kitchen = df[df["policy"] == "What the kitchen did"].iloc[0]
    plan = df[(df["policy"] == "Forecast") & (df["buffer"] == decision["recommended_buffer"])].iloc[
        0
    ]
    for row, colour, label, offset, side in (
        (kitchen, INK, "What the kitchen did", (9, 6), "left"),
        (
            plan,
            BLUE,
            f"Forecast + {decision['recommended_buffer']:.0%}\n(suggested)",
            (-8, -28),
            "right",
        ),
    ):
        x, y = row["sold_out_pct"] * 100, row["leftover_pct"] * 100
        ax.plot(x, y, "o", ms=9, color=colour, mec="white", mew=2)
        ax.annotate(label, (x, y), xytext=offset, textcoords="offset points", ha=side)
    ax.set_xlim(0, 13.5)
    ax.set_ylim(0)
    ax.set_xlabel("People who found their dish sold out (% of meals wanted)")
    ax.set_ylabel("Leftover portions (% of cooked)")
    ax.grid(True)
    _heading(
        fig,
        "The forecast gives fewer leftovers for the same number of sold-out meals",
        "Each line runs from no buffer (right) to 30% (left); lower and further left is better",
    )
    _save(fig, paths, "buffer_tradeoff")


ALL = (
    monthly_trend,
    weekday_pattern,
    busy_times,
    item_popularity,
    forecast_error,
    forecast_weeks,
    buffer_tradeoff,
)


def draw_all(paths: cfg.Paths) -> None:
    with plt.rc_context(STYLE):
        for draw in ALL:
            draw(paths)
