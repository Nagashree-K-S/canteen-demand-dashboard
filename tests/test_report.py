import pytest

from canteen import report

DECISION = {
    "baseline": "Same day last week",
    "challenger": "Ridge regression",
    "chosen_method": "Ridge regression",
    "challenger_beats_baseline": True,
    "test_wape_baseline": 0.15,
    "test_wape_challenger": 0.10,
    "test_weeks": 26,
}


@pytest.mark.parametrize("write", [report.verdict, report.plain_verdict])
def test_report_says_so_when_the_simple_estimate_wins(write):
    lost = DECISION | {
        "challenger_beats_baseline": False,
        "chosen_method": "Same day last week",
        "test_wape_challenger": 0.16,
    }
    assert write(DECISION) != write(lost)
    assert "same day last week" in write(lost).lower()


def test_verdict_names_the_winner():
    assert report.verdict(DECISION).startswith("The forecast won")
    lost = DECISION | {"challenger_beats_baseline": False}
    assert report.verdict(lost).startswith("The simple estimate won")


def test_lakh():
    assert report.lakh(747026) == "₹7.5 lakh"
