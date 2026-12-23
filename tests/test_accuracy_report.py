"""The accuracy report as committed. CI also runs the whole thing again: `uv run accuracy --check`."""

import json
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


def test_the_page_and_the_figures_belong_together() -> None:
    page = PAGE.read_text()
    for _, row in ROWS:
        assert row["name"] in page
    assert page.isascii()
