"""Static checks on the Power BI project. `canteen verify` runs the DAX itself."""

import json
import re

from canteen import powerbi
from canteen.warehouse import EXPORTS


def test_every_field_on_a_page_exists_in_the_model():
    model = powerbi.read_model()
    measures = {m["name"] for m in model["measures"]}
    used = powerbi.field_references()
    assert used
    for page, table, field in used:
        known = measures if table == "Measures" else model["tables"][table]["columns"]
        assert field in known, f"{page} uses {table}[{field}], which is not in the model"


def test_relationships_join_real_columns():
    model = powerbi.read_model()
    assert len(model["relationships"]) == 11
    for table, column, other, key in model["relationships"]:
        assert column in model["tables"][table]["columns"]
        assert key in model["tables"][other]["columns"]


def test_measures_only_use_known_measures_and_columns():
    model = powerbi.read_model()
    measures = {m["name"] for m in model["measures"]}
    for measure in model["measures"]:
        for table, name in re.findall(r"('[^']+'|\w+)?\[([^\]]+)\]", measure["dax"]):
            table = table.strip("'")
            known = model["tables"][table]["columns"] if table else measures
            assert name in known, f"{measure['name']} uses {table}[{name}]"


def test_pages_and_visuals_fit():
    pages = json.loads((powerbi.REPORT / "pages" / "pages.json").read_text(encoding="utf-8"))
    assert pages["pageOrder"] == ["today", "trends", "waste", "forecast"]
    for name in pages["pageOrder"]:
        boxes = []
        for file in (powerbi.REPORT / "pages" / name / "visuals").glob("*/visual.json"):
            box = json.loads(file.read_text(encoding="utf-8"))["position"]
            assert box["x"] + box["width"] <= 1280 and box["y"] + box["height"] <= 720
            boxes.append((box["x"], box["y"], box["x"] + box["width"], box["y"] + box["height"]))
        for i, a in enumerate(boxes):
            for b in boxes[i + 1 :]:
                apart = a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
                assert apart, f"visuals overlap on {name}"


def test_model_reads_only_exported_files():
    files = set()
    for table in powerbi.read_model()["tables"].values():
        files |= set(re.findall(r'"(\w+)\.csv"', table["query"]))
    assert files == set(EXPORTS)
