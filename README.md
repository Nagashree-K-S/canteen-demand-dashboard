# Canteen demand dashboard

A canteen cooks too much on some days and runs out on others. This project works out how many
meals to prepare, and shows how well that works.

> **The data is generated.** The numbers show what the method can do, not facts about a real canteen.

## Results

| Question | Answer |
|---|---|
| How far off is the forecast? | **10.6%** of meals, against 14.7% for "same day last week" (26 unseen weeks) |
| What if the kitchen had followed it? | Same amount cooked, 14% fewer leftovers, sold-out meals down from 6.2% to 3.3% |
| Do the totals match everywhere? | 33 of 33 agree across SQL, Excel and the Power BI measures |

![Leftovers against sold-out meals](reports/figures/buffer_tradeoff.png)

## What is here

| For | Open |
|---|---|
| The canteen manager | [reports/manager_summary.md](reports/manager_summary.md) |
| Kitchen staff | [excel/kitchen_planning.xlsx](excel/kitchen_planning.xlsx) |
| The dashboard | `powerbi/CanteenDemand.pbip` ([how to open it](docs/power_bi.md)) |
| Checking the forecast | [reports/forecast_report.md](reports/forecast_report.md) and [docs/methodology.md](docs/methodology.md) |
| Checking the totals | [reports/reconciliation.md](reports/reconciliation.md) |
| The data | [docs/data_dictionary.md](docs/data_dictionary.md) |
| The SQL | [sql/](sql/), one file per question in [sql/analysis/](sql/analysis/) |

## Run it

You need [uv](https://docs.astral.sh/uv/), which installs the right Python for you.

```powershell
uv sync
uv run canteen all     # about 3 minutes
uv run pytest          # about 1 minute
```

`canteen all` runs these steps in order. Each also runs alone, for example `uv run canteen forecast`.

| Step | What it does |
|---|---|
| `generate` | Creates two years of bookings, with realistic mistakes |
| `load` | Cleans them, records a reason for each rejected row, and fills the SQLite database |
| `analyse` | Runs the SQL questions |
| `forecast` | Tests four methods, picks one, and forecasts next week |
| `export` | Writes the CSV files that Excel and Power BI read |
| `report` | Draws the charts and writes the reports |
| `excel` | Builds the planning workbook with live Power Query connections |
| `verify` | Compares SQL, Excel and the Power BI measures |

The last two need Windows with Excel. Elsewhere, `excel` builds the workbook with a copy of the
data instead of live connections, and `verify` is skipped.

## How it fits together

```
raw CSV -> clean -> SQLite star schema -> SQL views -> analysis, charts, reports
                                      \-> forecast -> next week's cooking plan
                                      \-> CSV export -> Excel (Power Query) and Power BI (DAX)
```

"Meals wanted" is defined once, in [sql/02_views.sql](sql/02_views.sql): people who came for a meal,
whether or not they got one. Counting only meals served would hide demand on days the food ran out.
