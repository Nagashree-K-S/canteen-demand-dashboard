"""Check the Power BI project without needing Power BI Desktop.

The model's own Power Query and DAX text is loaded into Excel's data model, which runs the same
kind of DAX engine, and each measure is compared with the totals worked out in SQL.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from canteen import config as cfg
from canteen import excel

PROJECT = cfg.ROOT / "powerbi"
MODEL = PROJECT / "CanteenDemand.SemanticModel" / "definition"
REPORT = PROJECT / "CanteenDemand.Report" / "definition"

# Measure in the Power BI model -> name in control_totals.csv
SQL_NAMES = {
    "Bookings": "Bookings",
    "Collected": "Collected",
    "Sold out": "Sold out",
    "No-shows": "No-show",
    "Cancelled": "Cancelled",
    "Meals wanted": "Meals wanted",
    "Portions prepared": "Portions prepared",
    "Portions served": "Portions served",
    "Leftover portions": "Leftover portions",
    "Leftover cost": "Leftover cost (INR)",
    "Portions to cook": "Recommended portions",
}


def _unquote(name: str) -> str:
    return name.strip().strip("'")


def read_model() -> dict:
    """Pull tables, columns, measures and relationships out of the TMDL files."""
    tables, measures = {}, []
    for file in sorted((MODEL / "tables").glob("*.tmdl")):
        text = file.read_text(encoding="utf-8")
        name = _unquote(re.search(r"^table (.+)$", text, re.M).group(1))
        columns = [_unquote(c) for c in re.findall(r"^\tcolumn (.+)$", text, re.M)]
        source = text.split("source =", 1)[1]
        query = "\n".join(line.removeprefix("\t\t\t\t") for line in source.strip("\n").split("\n"))
        tables[name] = {"columns": columns, "query": query.strip()}
        for label, dax in re.findall(r"^\tmeasure ('[^']+'|\w+) = (.+)$", text, re.M):
            measures.append({"name": _unquote(label), "dax": dax})
    links = re.findall(
        r"fromColumn: ('[^']+'|\w+)\.('[^']+'|\w+)\n\s*toColumn: ('[^']+'|\w+)\.('[^']+'|\w+)",
        (MODEL / "relationships.tmdl").read_text(encoding="utf-8"),
    )
    relationships = [[_unquote(part) for part in link] for link in links]
    return {"tables": tables, "measures": measures, "relationships": relationships}


def field_references() -> list[tuple[str, str, str]]:
    """Every (page file, table, field) that a report visual uses."""
    found = []

    def walk(node: object, file: str) -> None:
        if isinstance(node, dict):
            for kind in ("Column", "Measure"):
                if kind in node and "Property" in node[kind]:
                    entity = node[kind]["Expression"]["SourceRef"]["Entity"]
                    found.append((file, entity, node[kind]["Property"]))
            for child in node.values():
                walk(child, file)
        elif isinstance(node, list):
            for child in node:
                walk(child, file)

    for file in sorted(REPORT.glob("pages/*/visuals/*/visual.json")):
        walk(json.loads(file.read_text(encoding="utf-8")), file.parent.name)
    return found


def evaluate_in_excel(paths: cfg.Paths) -> pd.DataFrame:
    """Return measure, session and value for every measure, computed by Excel's DAX engine."""
    model = read_model()
    model["tables"] = {k: v for k, v in model["tables"].items() if k != "Measures"}
    model["data_folder"] = str(paths.processed) + "\\"
    model["sessions"] = list(cfg.SESSIONS["session_name"])
    with tempfile.TemporaryDirectory() as folder:
        spec, out = Path(folder) / "model.json", Path(folder) / "values.json"
        spec.write_text(json.dumps(model), encoding="utf-8")
        script = PROJECT / "evaluate_measures.ps1"
        done = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                "-Spec",
                str(spec),
                "-Out",
                str(out),
            ],
            capture_output=True,
            text=True,
            timeout=400,
        )
        if done.returncode != 0:
            raise RuntimeError(f"DAX check failed:\n{done.stdout}\n{done.stderr}")
        return pd.DataFrame(json.loads(out.read_text(encoding="utf-8-sig")))


def _excel_totals(paths: cfg.Paths) -> pd.DataFrame:
    with warnings.catch_warnings():
        # openpyxl cannot keep Excel's drop-down lists. That is harmless here: nothing is saved.
        warnings.filterwarnings("ignore", message="Data Validation extension")
        sheet = load_workbook(paths.excel / excel.NAME, data_only=True)["Check"]
    rows = [r[:3] for r in sheet.iter_rows(min_row=6, values_only=True) if r[0]]
    return pd.DataFrame(rows, columns=["measure", "session", "Excel"])


def reconcile(paths: cfg.Paths) -> pd.DataFrame:
    """Compare SQL, the Excel workbook and the Power BI measures, and write the report."""
    names = cfg.SESSIONS.set_index("session_id")["session_name"]
    sql = pd.read_csv(paths.processed / "control_totals.csv")
    sql["session"] = sql["session_id"].map(names)
    sql = sql.rename(columns={"value": "SQL"})[["measure", "session", "SQL"]]
    dax = evaluate_in_excel(paths)
    dax.to_csv(paths.tables / "dax_values.csv", index=False)
    dax = dax[(dax["session"] != "All") & dax["measure"].isin(SQL_NAMES)]
    dax = dax.assign(measure=dax["measure"].map(SQL_NAMES), DAX=dax["value"].astype(float))
    table = sql.merge(_excel_totals(paths), how="outer", on=["measure", "session"])
    table = table.merge(dax[["measure", "session", "DAX"]], how="outer", on=["measure", "session"])
    numbers = table[["SQL", "Excel", "DAX"]].astype(float)
    table["agrees"] = numbers.notna().all(axis=1) & (
        numbers.sub(numbers["SQL"], axis=0).abs().max(axis=1) < 0.005
    )
    table.to_csv(paths.tables / "reconciliation.csv", index=False)

    rows = [
        f"| {r.measure} | {r.session} | {r.SQL:,.0f} | {r.Excel:,.0f} | {r.DAX:,.0f} | "
        f"{'Yes' if r.agrees else '**NO**'} |"
        for r in table.itertuples()
    ]
    agreed = int(table["agrees"].sum())
    text = f"""# Do SQL, Excel and Power BI agree?

**{agreed} of {len(table)} totals agree.**

- **SQL** adds up the database tables.
- **Excel** counts the rows itself with Power Query in the planning workbook.
- **DAX** runs the measures from the Power BI project in Excel's data model engine, using the
  project's own Power Query and DAX text. It checks the model, not how the report pages look.

| Measure | Session | SQL | Excel | DAX | Agrees |
|---|---|---:|---:|---:|---|
{chr(10).join(rows)}
"""
    (paths.reports / "reconciliation.md").write_text(text, encoding="utf-8")
    return table


def can_run_excel() -> bool:
    return sys.platform == "win32" and shutil.which("powershell") is not None
