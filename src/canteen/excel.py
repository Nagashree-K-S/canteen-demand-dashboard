"""Build the kitchen planning workbook.

openpyxl lays out the sheets and formulas. On Windows with Excel installed, connect_queries.ps1
then attaches the Power Query sources, refreshes them, and saves calculated values. Without
Excel the workbook still opens and works, using a copy of the data instead of live queries.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from canteen import config as cfg

NAME = "kitchen_planning.xlsx"
MAX_LINES = 14
SESSION_NAMES = list(cfg.SESSIONS["session_name"])

HEAD = PatternFill("solid", fgColor="1757AC")
INPUT = PatternFill("solid", fgColor="FFF7DB")
BAND = PatternFill("solid", fgColor="EEF4FC")
THIN = Border(bottom=Side(style="thin", color="E0E0E0"))
WRAP = Alignment(wrap_text=True, vertical="top")
DATE = "ddd d mmm yyyy"

# measure on the Check sheet -> (data sheet, column letter) pairs to add up, sign included
CHECKS = {
    "Bookings": [("data_bookings", "C", 1)],
    "Collected": [("data_bookings", "D", 1)],
    "Sold out": [("data_bookings", "E", 1)],
    "Meals wanted": [("data_bookings", "D", 1), ("data_bookings", "E", 1)],
    "No-show": [("data_bookings", "F", 1)],
    "Cancelled": [("data_bookings", "G", 1)],
    "Portions prepared": [("data_kitchen", "C", 1)],
    "Portions served": [("data_kitchen", "D", 1)],
    "Leftover portions": [("data_kitchen", "C", 1), ("data_kitchen", "D", -1)],
    "Leftover cost (INR)": [("data_kitchen", "E", 1)],
}


def _data_frames(paths: cfg.Paths) -> dict[str, pd.DataFrame]:
    """The same tables Power Query produces, for machines without Excel."""

    def read(name: str, dates: tuple[str, ...] = ()) -> pd.DataFrame:
        return pd.read_csv(paths.processed / f"{name}.csv", parse_dates=list(dates))

    names = cfg.SESSIONS[["session_id", "session_name"]]
    items = read("dim_item")
    plan = read("fact_item_plan", ("date",)).merge(names, on="session_id")
    plan = plan.merge(items[["item_id", "item_name", "diet", "portion_kg"]], on="item_id")
    book = read("fact_booking", ("service_date",)).merge(names, on="session_id")
    counts = book.pivot_table(
        index=["service_date", "session_name"],
        columns="status",
        values="booking_id",
        aggfunc="count",
        fill_value=0,
    )
    counts["bookings"] = counts.sum(axis=1)
    counts = counts.rename(
        columns={
            "Collected": "collected",
            "Sold out": "sold_out",
            "No-show": "no_shows",
            "Cancelled": "cancelled",
        }
    ).reset_index()
    log = read("fact_production", ("service_date",)).merge(names, on="session_id")
    log = log.merge(items[["item_id", "unit_cost_inr"]], on="item_id")
    log["leftover_cost_inr"] = (log["portions_prepared"] - log["portions_served"]) * log[
        "unit_cost_inr"
    ]
    kitchen = log.groupby(["service_date", "session_name"], as_index=False).agg(
        prepared=("portions_prepared", "sum"),
        served=("portions_served", "sum"),
        leftover_cost_inr=("leftover_cost_inr", "sum"),
    )
    calendar = read("dim_date", ("date",)).sort_values("date").tail(7)
    control = read("control_totals").merge(names, on="session_id")
    plan_columns = [
        "plan_key",
        "date",
        "session_name",
        "item_name",
        "diet",
        "forecast",
        "last_week",
        "portion_kg",
    ]
    calendar_columns = [
        "date",
        "weekday_name",
        "is_open",
        "holiday_name",
        "event_name",
        "is_bridge_day",
    ]
    booking_columns = [
        "service_date",
        "session_name",
        "bookings",
        "collected",
        "sold_out",
        "no_shows",
        "cancelled",
    ]
    return {
        "data_plan": plan.sort_values("plan_key")[plan_columns],
        "data_calendar": calendar[calendar_columns],
        "data_bookings": counts[booking_columns],
        "data_kitchen": kitchen,
        "data_control": control[["measure", "session_name", "value"]],
    }


def _title(ws: Worksheet, title: str, note: str) -> None:
    ws["A1"] = title
    ws["A1"].font = Font(size=16, bold=True, color="191919")
    ws["A2"] = note
    ws["A2"].font = Font(size=10, color="666666")
    ws.sheet_view.showGridLines = False


NUMBER_HEADERS = {
    "Buffer",
    *SESSION_NAMES,
    "Same day last week",
    "Forecast",
    "Cook this many",
    "Food weight (kg)",
    "Week total",
    "Cooked",
    "Served",
    "Left over",
    "Left over %",
    "Excel",
    "SQL",
    "Difference",
}


def _header(ws: Worksheet, row: int, labels: list[str], first_column: int = 1) -> None:
    for offset, label in enumerate(labels):
        cell = ws.cell(row, first_column + offset, label)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEAD
        side = "right" if label in NUMBER_HEADERS else "left"
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal=side)


def _widths(ws: Worksheet, widths: list[float]) -> None:
    for number, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(number)].width = width


def _write_data(ws: Worksheet, frame: pd.DataFrame) -> None:
    ws.append(list(frame.columns))
    for row in frame.itertuples(index=False):
        ws.append(
            [
                None if pd.isna(v) else v.to_pydatetime() if isinstance(v, pd.Timestamp) else v
                for v in row
            ]
        )
    for number, name in enumerate(frame.columns, start=1):
        if name in ("date", "service_date"):
            for cell in ws[get_column_letter(number)][1:]:
                cell.number_format = "yyyy-mm-dd"
    _widths(ws, [16] * len(frame.columns))


def _settings_sheet(ws: Worksheet, buffer: float) -> None:
    _title(ws, "Settings", "Yellow cells are yours to change. Everything else is calculated.")
    _header(ws, 4, ["Session", "Buffer"])
    for row, name in enumerate(SESSION_NAMES, start=5):
        ws.cell(row, 1, name)
        cell = ws.cell(row, 2, buffer)
        cell.number_format, cell.fill = "0%", INPUT
    ws["D5"] = (
        "Buffer: extra portions cooked on top of the forecast. More buffer means fewer people find "
        "their dish sold out, but more food left over."
    )
    ws["A9"], ws["B9"] = "Round up to", 1
    ws["B9"].fill = INPUT
    ws["D9"] = "Use 5 or 10 to cook in round numbers. 1 means no rounding beyond whole portions."

    ws["A12"] = "Extra guests expected"
    ws["A12"].font = Font(bold=True, size=12)
    ws["A13"] = (
        "Visitors or absences you already know about, e.g. 30 or -20. Clear these cells every week."
    )
    ws["A13"].font = Font(color="666666")
    _header(ws, 14, ["Date", *SESSION_NAMES])
    for offset in range(7):
        row = 15 + offset
        ws.cell(row, 1, f"=data_calendar!A{offset + 2}").number_format = DATE
        for column in range(2, 5):
            ws.cell(row, column).fill = INPUT

    ws["A24"] = "Data folder"
    ws["A24"].font = Font(bold=True)
    ws["B24"] = (
        '=SUBSTITUTE(SUBSTITUTE(LEFT(CELL("filename",A1),FIND("[",CELL("filename",A1))-1)&"|",'
        '"excel\\|","data\\processed\\"),"|","")'
    )
    ws["A25"] = (
        "Worked out from where this workbook is saved. If Data > Refresh All cannot find the files, "
        "type the full folder path here, ending with a backslash."
    )
    ws["A25"].font = Font(color="666666")
    _widths(ws, [20, 12, 12, 12, 60])
    percent = DataValidation(type="decimal", operator="between", formula1="0", formula2="1")
    whole = DataValidation(type="whole", operator="between", formula1="1", formula2="50")
    guests = DataValidation(
        type="whole", operator="between", formula1="-500", formula2="500", allow_blank=True
    )
    for rule, cells in ((percent, "B5:B7"), (whole, "B9"), (guests, "B15:D21")):
        rule.showErrorMessage = True
        rule.error = "Please enter a number in the allowed range."
        ws.add_data_validation(rule)
        rule.add(cells)


def _cook(forecast: str, day: str, session: str) -> str:
    """Portions to cook: forecast, scaled for extra guests, plus buffer, rounded up."""
    extra = f"SUMIFS(INDEX(Settings!$B$15:$D$21,0,MATCH({session},Settings!$B$14:$D$14,0)),Settings!$A$15:$A$21,{day})"
    sitting = f"SUMIFS(data_plan!$F:$F,data_plan!$B:$B,{day},data_plan!$C:$C,{session})"
    buffer = f"INDEX(Settings!$B$5:$B$7,MATCH({session},Settings!$A$5:$A$7,0))"
    return f"CEILING(ROUND(MAX(0,{forecast}*(1+{extra}/{sitting}))*(1+{buffer}),6),Settings!$B$9)"


def _plan_sheet(ws: Worksheet, first_day: pd.Timestamp) -> None:
    _title(ws, "What to cook", "Pick a date in the yellow cell, then print this page.")
    ws["A4"], ws["B4"] = "Date", first_day.to_pydatetime()
    ws["B4"].number_format, ws["B4"].fill = DATE, INPUT
    ws["B4"].font = Font(bold=True, size=12)
    ws["B4"].alignment = Alignment(horizontal="left")
    dates = DataValidation(type="list", formula1="=data_calendar!$A$2:$A$8", showErrorMessage=True)
    dates.error = "Please pick one of the dates in the list."
    ws.add_data_validation(dates)
    dates.add("B4")
    look = "INDEX(data_calendar!{0}:{0},MATCH($B$4,data_calendar!$A:$A,0))"
    holiday, event = look.format("$D"), look.format("$E")
    ws["A5"] = "Note"
    ws["B5"] = (
        f'=IF({look.format("$C")}=0,"Canteen closed"&IF({holiday}="",""," - "&{holiday}),'
        f'IF({event}<>"","Event: "&{event},'
        f'IF({look.format("$F")}=1,"Beside a holiday: expect fewer people","Normal day")))'
    )
    _header(
        ws,
        7,
        [
            "Session",
            "Dish",
            "Type",
            "Same day last week",
            "Forecast",
            "Cook this many",
            "Food weight (kg)",
            "Cooked (write in)",
            "Left over (write in)",
        ],
    )
    ws.row_dimensions[7].height = 32
    for line in range(1, MAX_LINES + 1):
        row = 7 + line
        key = f"(YEAR($B$4)*10000+MONTH($B$4)*100+DAY($B$4))*100+{line}"
        match = f"MATCH({key},data_plan!$A:$A,0)"
        for column, source in ((1, "C"), (2, "D"), (3, "E"), (4, "G"), (5, "F")):
            ws.cell(row, column, f'=IFERROR(INDEX(data_plan!${source}:${source},{match}),"")')
        ws.cell(row, 5).number_format = "0"
        ws.cell(row, 6, f'=IF($B{row}="","",{_cook(f"$E{row}", "$B$4", f"$A{row}")})')
        ws.cell(row, 6).font = Font(bold=True, size=12)
        weight = f"$F{row}*INDEX(data_plan!$H:$H,{match})"
        ws.cell(row, 7, f'=IF($B{row}="","",{weight})').number_format = "0.0"
        for column in range(1, 10):
            ws.cell(row, column).border = THIN
    total = 8 + MAX_LINES
    ws.cell(total, 1, "Total")
    for column in (4, 5, 6, 7):
        letter = get_column_letter(column)
        ws.cell(total, column, f"=SUM({letter}8:{letter}{total - 1})").number_format = (
            "0.0" if column == 7 else "#,##0"
        )
    for column in range(1, 10):
        ws.cell(total, column).font = Font(bold=True)
        ws.cell(total, column).fill = BAND
    _widths(ws, [13, 28, 11, 12, 11, 12, 12, 13, 13])
    ws.freeze_panes = "A8"
    _printable(ws, f"A1:I{total}")


def _week_sheet(ws: Worksheet) -> None:
    _title(ws, "Week at a glance", "Portions to cook for each dish. Uses the buffers in Settings.")
    _header(ws, 4, ["Session", "Dish"])
    for offset in range(7):
        cell = ws.cell(4, 3 + offset, f"=data_calendar!A{offset + 2}")
        cell.number_format = "ddd d mmm"
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), HEAD
        cell.alignment = Alignment(horizontal="right", vertical="center")
    names = cfg.SESSIONS.set_index("session_id")["session_name"]
    for row, item in enumerate(cfg.ITEMS.itertuples(), start=5):
        ws.cell(row, 1, names[item.session_id])
        ws.cell(row, 2, item.item_name)
        for offset in range(7):
            column = get_column_letter(3 + offset)
            day = f"{column}$4"
            forecast = (
                f"SUMIFS(data_plan!$F:$F,data_plan!$B:$B,{day},data_plan!$D:$D,$B{row},"
                f"data_plan!$C:$C,$A{row})"
            )
            ws[f"{column}{row}"] = f'=IF({forecast}=0,"",{_cook(forecast, day, f"$A{row}")})'
        for column in range(1, 10):
            ws.cell(row, column).border = THIN
    total = 5 + len(cfg.ITEMS)
    ws.cell(total, 1, "Total")
    for column in range(3, 10):
        letter = get_column_letter(column)
        closed = f"data_calendar!C{column - 1}=0"
        ws.cell(total, column, f'=IF({closed},"Closed",SUM({letter}5:{letter}{total - 1}))')
        ws.cell(total, column).alignment = Alignment(horizontal="right")
    for column in range(1, 10):
        ws.cell(total, column).font = Font(bold=True)
        ws.cell(total, column).fill = BAND
    _widths(ws, [13, 28, *[12] * 7])
    ws.freeze_panes = "C5"
    _printable(ws, f"A1:I{total}")


def _log_sheet(ws: Worksheet) -> None:
    _title(
        ws,
        "Leftover log",
        "Fill in the yellow cells after each sitting. This is how the forecast gets checked.",
    )
    _header(
        ws,
        4,
        ["Date", "Session", "Dish", "Cooked", "Served", "Left over", "Left over %", "Ran out?"],
    )
    last = 4 + 200
    for row in range(5, last + 1):
        for column in range(1, 6):
            ws.cell(row, column).fill = INPUT
        ws.cell(row, 1).number_format = DATE
        ws.cell(row, 6, f'=IF(COUNT(D{row}:E{row})<2,"",D{row}-E{row})')
        ws.cell(row, 7, f'=IF(OR(F{row}="",D{row}=0),"",F{row}/D{row})').number_format = "0%"
        ws.cell(row, 8, f'=IF(F{row}="","",IF(F{row}=0,"Yes","No"))')
    session = DataValidation(type="list", formula1=f'"{",".join(SESSION_NAMES)}"', allow_blank=True)
    dish = DataValidation(
        type="list", formula1=f"=Week!$B$5:$B${4 + len(cfg.ITEMS)}", allow_blank=True
    )
    count = DataValidation(type="whole", operator="between", formula1="0", formula2="5000")
    served = DataValidation(type="custom", formula1="=AND(E5>=0,E5<=D5)")
    served.error = "Served cannot be more than cooked."
    for rule, cells in ((session, "B"), (dish, "C"), (count, "D"), (served, "E")):
        rule.showErrorMessage = True
        ws.add_data_validation(rule)
        rule.add(f"{cells}5:{cells}{last}")
    _widths(ws, [18, 13, 28, 10, 10, 11, 12, 10])
    ws.freeze_panes = "A5"


def _check_sheet(ws: Worksheet) -> None:
    _title(
        ws,
        "Do the totals agree?",
        "Excel counts every row itself, then compares with the totals from the SQL database.",
    )
    ws["A3"] = "Result"
    ws["A3"].font = Font(bold=True)
    _header(ws, 5, ["Measure", "Session", "Excel", "SQL", "Difference", "Status"])
    row = 6
    lines = [(m, s) for m in [*CHECKS, "Recommended portions"] for s in SESSION_NAMES]
    for measure, session in lines:
        ws.cell(row, 1, measure)
        ws.cell(row, 2, session)
        if measure in CHECKS:
            parts = [
                f"{'+' if sign > 0 else '-'}SUMIFS({sheet}!${col}:${col},{sheet}!$B:$B,$B{row})"
                for sheet, col, sign in CHECKS[measure]
            ]
            ws.cell(row, 3, "=" + "".join(parts).lstrip("+"))
        else:
            # Only comparable while Settings still hold the suggested values.
            ws.cell(
                row,
                3,
                f"=SUMIFS(Week!$J$5:$J${4 + len(cfg.ITEMS)},Week!$A$5:$A${4 + len(cfg.ITEMS)},$B{row})",
            )
        ws.cell(
            row,
            4,
            f"=SUMIFS(data_control!$C:$C,data_control!$A:$A,$A{row},data_control!$B:$B,$B{row})",
        )
        ws.cell(row, 5, f"=ROUND(C{row}-D{row},2)")
        changed = "Settings changed" if measure == "Recommended portions" else "DIFFERENT"
        ws.cell(row, 6, f'=IF(E{row}=0,"Agrees","{changed}")')
        for column in (3, 4, 5):
            ws.cell(row, column).number_format = "#,##0"
        for column in range(1, 7):
            ws.cell(row, column).border = THIN
        row += 1
    ws["B3"] = (
        f'=IF(COUNTIF(F6:F{row - 1},"DIFFERENT")=0,"All totals agree",'
        f'COUNTIF(F6:F{row - 1},"DIFFERENT")&" totals differ")'
    )
    ws["B3"].font = Font(bold=True)
    good = PatternFill("solid", bgColor="DDF3E0")
    bad = PatternFill("solid", bgColor="FADCDC")
    ws.conditional_formatting.add(
        f"F6:F{row - 1}", CellIsRule(operator="equal", formula=['"Agrees"'], fill=good)
    )
    ws.conditional_formatting.add(
        f"F6:F{row - 1}", CellIsRule(operator="equal", formula=['"DIFFERENT"'], fill=bad)
    )
    ws.conditional_formatting.add("B3", FormulaRule(formula=['$B$3="All totals agree"'], fill=good))
    ws.conditional_formatting.add("B3", FormulaRule(formula=['$B$3<>"All totals agree"'], fill=bad))
    _widths(ws, [24, 18, 14, 14, 13, 18])
    ws.freeze_panes = "A6"


def _printable(ws: Worksheet, area: str) -> None:
    ws.print_area = area
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def build(paths: cfg.Paths, use_excel: bool | None = None) -> str:
    frames = _data_frames(paths)
    decision = json.loads((paths.tables / "forecast_decision.json").read_text(encoding="utf-8"))
    open_days = frames["data_calendar"].query("is_open == 1")["date"]

    book = Workbook()
    book.remove(book.active)
    sheets = {
        n: book.create_sheet(n) for n in ("Plan", "Week", "Leftover log", "Settings", "Check")
    }
    for name, frame in frames.items():
        _write_data(book.create_sheet(name), frame)
    _settings_sheet(sheets["Settings"], decision["recommended_buffer"])
    _plan_sheet(sheets["Plan"], open_days.iloc[0])
    _week_sheet(sheets["Week"])
    week = sheets["Week"]
    _header(week, 4, ["Week total"], first_column=10)
    for row in range(5, 5 + len(cfg.ITEMS)):
        week.cell(row, 10, f"=SUM(C{row}:I{row})").border = THIN
    _log_sheet(sheets["Leftover log"])
    _check_sheet(sheets["Check"])
    book.defined_names["DataFolder"] = DefinedName("DataFolder", attr_text="Settings!$B$24")

    target = paths.excel / NAME
    book.save(target)

    script = cfg.ROOT / "excel" / "connect_queries.ps1"
    if use_excel is None:
        use_excel = sys.platform == "win32" and shutil.which("powershell") is not None
    if not use_excel:
        return f"{target.name} built with a copy of the data (no live queries)"
    done = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-Workbook",
            str(target),
            "-QueryFolder",
            str(script.parent / "power_query"),
        ],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if done.returncode == 2:
        return f"{target.name} built with a copy of the data (Excel is not installed)"
    if done.returncode != 0:
        raise RuntimeError(f"Excel could not finish the workbook:\n{done.stdout}\n{done.stderr}")
    return done.stdout.strip()
