"""The accuracy report as committed. CI also runs the whole thing again: `uv run accuracy --check`."""

import json
import re
from typing import Any

import pytest

from silt_fence_estimator.accuracy.report import FIGURES, PAGE

FIGURE_SETS: dict[str, Any] = json.loads(FIGURES.read_text())
ROWS = [
    *[(f"{condition}/{row['key']}", row) for condition, rows in FIGURE_SETS["control"].items() for row in rows],
    *[(f"real/{row['key']}", row) for row in FIGURE_SETS["real"]],
]


def test_every_site_is_reported_in_every_condition() -> None:
    assert {len(rows) for rows in FIGURE_SETS["control"].values()} == {12}
    assert set(FIGURE_SETS["control"]) == {"clean", "noise", "gaps", "spikes", "all"}
    assert len(FIGURE_SETS["real"]) == 10


@pytest.mark.parametrize(("key", "row"), ROWS, ids=[key for key, _ in ROWS])
def test_every_bad_row_says_why(key: str, row: dict[str, Any]) -> None:
    if row["percent"] is not None and abs(row["percent"]) > 5:
        assert row["note"], f"{key} is off by {row['percent']} % and nobody wrote down why"


def test_the_readme_quotes_the_report_word_for_word() -> None:
    page = PAGE.read_text()
    readme = (PAGE.parent.parent / "README.md").read_text()
    rows = [line for line in readme.splitlines() if line.startswith("| 12 control sites")]
    assert len(rows) == 5
    assert set(rows) <= set(page.splitlines())
    for sentence in (r"It found .*? are the same feet\.", r"Moving an outline .*? at most\."):
        [said] = re.findall(sentence, " ".join(readme.split()))
        assert said in " ".join(page.split())
    worst = max(abs(row["percent"]) for row in FIGURE_SETS["real"])
    assert f"differs by {worst:.0f} percent" in " ".join(readme.split())


def test_the_method_page_counts_the_tuning_table_right() -> None:
    cells = [line.strip("| ").split("|") for line in (PAGE.parent / "tuning.md").read_text().splitlines()]
    [committed, *others] = [float(row[-1].split("/")[0]) for row in cells if "/" in row[-1] and len(row) == 8]
    near = sum(abs(wrong - committed) <= 0.5 for wrong in others)
    method = " ".join((PAGE.parent / "method.md").read_text().split())
    assert f"Of the {len(others)} other values tried there, {near} change the wrong feet by half a" in method


def test_the_moved_outlines_are_the_reported_ones() -> None:
    drawn = {row["key"]: row["measured_ft"] for row in FIGURE_SETS["real"]}
    assert {row["key"]: row["drawn_ft"] for row in FIGURE_SETS["moved"]} == drawn
    assert all(len(row["moved_ft"]) == len(row["undecided_ft"]) == 8 for row in FIGURE_SETS["moved"])


def test_the_page_and_the_figures_belong_together() -> None:
    page = PAGE.read_text()
    for _, row in ROWS:
        assert row["name"] in page
    assert page.isascii()
