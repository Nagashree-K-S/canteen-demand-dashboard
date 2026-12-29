"""The workbook layout, built without Excel so it also runs on a build server."""

import re

import pytest
from openpyxl import load_workbook

from canteen import config as cfg
from canteen import excel, pipeline


@pytest.fixture(scope="module")
def book(paths):
    pipeline.step_forecast(paths)
    pipeline.step_export(paths)
    excel.build(paths, use_excel=False)
    return load_workbook(paths.excel / excel.NAME)


def test_sheets_and_named_folder(book):
    assert book.sheetnames[:5] == ["Plan", "Week", "Leftover log", "Settings", "Check"]
    assert "DataFolder" in book.defined_names


def test_formulas_point_at_real_sheets(book):
    for sheet in book:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    for name in re.findall(r"(\w+)!", cell.value):
                        assert name in book.sheetnames, f"{sheet.title}!{cell.coordinate}"


def test_queries_match_the_data_sheets(book, paths):
    """Formulas use fixed columns, so each query must return the same columns in order."""
    frames = excel._data_frames(paths)
    folder = cfg.ROOT / "excel" / "power_query"
    assert {f.stem for f in folder.glob("*.m")} == set(frames)
    for name, frame in frames.items():
        assert [c.value for c in book[name][1]] == list(frame.columns)
        assert len(frame) == book[name].max_row - 1


def test_plan_has_room_for_the_longest_menu(paths):
    plan = excel._data_frames(paths)["data_plan"]
    assert plan.groupby("date").size().max() <= excel.MAX_LINES
