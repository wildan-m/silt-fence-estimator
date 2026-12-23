"""The `accuracy` command: runs every reported site and writes docs/accuracy.md.

    uv run accuracy            run everything, write the report, print the summary
    uv run accuracy --check    run everything, and fail when the committed report says anything else

The same figures go to data/accuracy.json, which is what the Accuracy page of the desk shows.
"""

import argparse
import json
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

from silt_fence_estimator.accuracy.disturb import CONDITIONS, LEVELS
from silt_fence_estimator.accuracy.tables import (
    DRAWS,
    MOVED_M,
    MOVES,
    ControlRow,
    MovedRow,
    RealRow,
    Report,
    build_report,
)
from silt_fence_estimator.units import feet

PACKAGE = Path(__file__).parent.parent
FIGURES = PACKAGE / "data" / "accuracy.json"
PAGE = PACKAGE.parent.parent / "docs" / "accuracy.md"

TITLES = {
    "clean": "Clean ground",
    "noise": "With noise",
    "gaps": "With holes in the data",
    "spikes": "With trees and buildings left in the data",
    "all": "With all three",
}


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="accuracy", description="Measure the measuring method and write the report.")
    parser.add_argument("--check", action="store_true", help="write nothing; fail when the committed report differs")
    options = parser.parse_args(arguments)

    report = build_report()
    page, figures = render(report), json.dumps(report.as_json(), indent=1) + "\n"
    print(summary(report))
    if not options.check:
        PAGE.parent.mkdir(exist_ok=True)
        PAGE.write_text(page, encoding="ascii")
        FIGURES.write_text(figures, encoding="ascii")
        print(f"\nWrote {PAGE} and {FIGURES}")
        return 0
    stale = [path.name for path, text in ((PAGE, page), (FIGURES, figures)) if not _holds(path, text)]
    if stale:
        print(
            f"\nThe committed {' and '.join(stale)} differ from this run. Run `uv run accuracy` and commit the result."
        )
        return 1
    print("\nThe committed report matches this run.")
    return 0


def _holds(path: Path, text: str) -> bool:
    return path.exists() and path.read_text(encoding="ascii") == text


def totals(rows: Iterable[ControlRow]) -> dict[str, float]:
    """Sums over sites. Wrong feet count both ways, so that a miss here cannot hide an extra there."""
    rows = list(rows)
    known, outline = sum(row.known_ft for row in rows), sum(row.outline_ft for row in rows)
    wrong = sum(row.missed_ft + row.extra_ft for row in rows)
    return {
        "known": known,
        "measured": sum(row.measured_ft for row in rows),
        "undecided": sum(row.undecided_ft for row in rows),
        "wrong_percent": round(100 * wrong / known, 1),
        "undecided_percent": round(100 * sum(row.undecided_ft for row in rows) / outline, 1),
    }


def summary(report: Report) -> str:
    lines = ["Control sites (12, answers from geometry):"]
    for condition in CONDITIONS:
        t = totals(report.control[condition])
        lines.append(
            f"  {TITLES[condition]:42s} known {t['known']:>6,} ft  measured {t['measured']:>6,} ft  "
            f"wrong {t['wrong_percent']:4.1f} %  undecided {t['undecided_percent']:4.1f} % of the outline"
        )
    second, measured = sum(row.second_ft for row in report.real), sum(row.measured_ft for row in report.real)
    both, undecided = sum(row.both_ft for row in report.real), sum(row.undecided_ft for row in report.real)
    lines += [
        f"Real ground ({len(report.real)}, against flow routing):",
        f"  second method {second:,} ft  measured {measured:,} ft  both {both:,} ft  undecided {undecided:,} ft",
    ]
    lines += [
        f"  {row.name:52s} {_signed(row.difference_ft):>7s} ft {_percent(row.percent):>9s}" for row in report.real
    ]
    middle, most = report.moved_changes
    lines += [
        f"The same outlines moved {_moved_by()} to {MOVES} sides ({len(report.moved) * MOVES} measurements):",
        f"  the total changes by {middle:.1f} % or less in half of them, and by {most:.1f} % at most",
    ]
    return "\n".join(lines)


def _moved_by() -> str:
    return f"{feet(MOVED_M):.0f} ft"


# ---- the page


def render(report: Report) -> str:
    clean, worst = totals(report.control["clean"]), totals(report.control["all"])
    second, measured = sum(row.second_ft for row in report.real), sum(row.measured_ft for row in report.real)
    both = sum(row.both_ft for row in report.real)
    parts = [
        "# Accuracy report",
        "Written by `uv run accuracy`. Do not edit it by hand: CI runs the same command and fails when this file "
        "says anything else. How the measuring works, and what each word means, is in [method.md](method.md).",
        "The sites on this page were committed before any threshold was chosen, and no threshold was chosen on them. "
        "Thresholds come from a separate set, see [tuning.md](tuning.md). Poor results stay in.",
        "## In short",
        _table(
            ["Sites", "Right answer", "Measured", "Wrong feet", "Undecided"],
            [
                [
                    f"12 control sites, {TITLES[c].lower()}",
                    f"{t['known']:,} ft",
                    f"{t['measured']:,} ft",
                    f"{t['wrong_percent']:.1f} % of the right answer",
                    f"{t['undecided_percent']:.1f} % of the outline",
                ]
                for c in CONDITIONS
                for t in [totals(report.control[c])]
            ],
        ),
        f"On the {len(report.real)} sites on real ground there is no right answer, only a second opinion. It found "
        f"{second:,} ft, the tool measured {measured:,} ft, and {both:,} ft are the same feet.",
        _moved_in_short(report),
        "Wrong feet count both ways: fence where water does not leave, and no fence where it does. A total can look "
        "right while the run is in the wrong place, so the two are never set off against each other.",
        "## Control sites",
        "Twelve outlines on ground given by a formula, so the right answer follows from geometry. The formulas and "
        "the hand-worked answers are in `src/silt_fence_estimator/accuracy/control.py`. A test walks every outline in "
        "one-centimeter steps as a second check on the hand-worked figures.",
    ]
    for condition in CONDITIONS:
        t = totals(report.control[condition])
        level = LEVELS[condition]
        draws = "" if condition == "clean" else f" Each figure is the mean of {DRAWS} random draws."
        parts += [
            f"### {TITLES[condition]}",
            level + draws,
            _table(
                [
                    "Site",
                    "Right answer ft",
                    "Measured ft",
                    "Difference ft",
                    "Percent",
                    "Undecided ft",
                    "Missed ft",
                    "Extra ft",
                    "Note",
                ],
                [_control_cells(row) for row in report.control[condition]],
                "lrrrrrrrl",
            ),
            f"All twelve: {t['wrong_percent']:.1f} % wrong, {t['undecided_percent']:.1f} % of the outline undecided.",
        ]
    parts += [
        "## Real ground",
        "Ten made-up outlines on USGS 1 m elevation. The second method pours water over the raster and counts where "
        "it crosses the outline. It shares only the raster and the definition of leaving with the measuring method.",
        "It is a second opinion, not the truth. It has no word for doubt, so it always answers, also on flat ground "
        "and where the outline follows the fall. How far off it is by itself is shown further down.",
        _table(
            [
                "Site",
                "Survey",
                "Second method ft",
                "Measured ft",
                "Difference ft",
                "Percent",
                "Undecided ft",
                "Same feet",
                "Runoff through the runs",
                "Note",
            ],
            [_real_cells(row) for row in report.real],
            "llrrrrrrrl",
        ),
        "Same feet are the feet that both methods call fence. Runoff is the share of the water falling on the site "
        "that the second method sends across the line inside a measured run; the rest crosses in undecided stretches "
        "or where no fence was called for.",
        f"## When the line is drawn {_moved_by()} off",
        "No line on a map is exact to the foot, and USGS heights and map coordinates lie three to seven feet apart to "
        "begin with (see Position in [method.md](method.md)). So each outline on real ground is measured "
        f"{MOVES} more times, moved as a whole by {_moved_by()} ({MOVED_M:g} m), once to every side.",
        _table(
            [
                "Site",
                "As drawn ft",
                "Least ft",
                "Most ft",
                "Largest change",
                "Undecided ft, least to most",
                "Turned round ft",
            ],
            [_moved_cells(row) for row in report.moved],
            "lrrrrrr",
        ),
        "Turned round are feet that are fence for one position of the line and no fence for the other, on average over "
        "the moves. Feet that become undecided, or stop being so, are not in it: the estimator is asked about those.",
        _moved_in_short(report),
        "## How good the second method is",
        "The same flow routing on the control sites, where the right answer is known.",
        _table(
            ["Site", "Ground", "Right answer ft", "Second method ft", "Missed ft", "Extra ft"],
            [
                [
                    row.name,
                    row.condition,
                    f"{row.known_ft:,}",
                    f"{row.second_ft:,}",
                    f"{row.missed_ft:,}",
                    f"{row.extra_ft:,}",
                ]
                for row in report.second
            ],
            "llrrrr",
        ),
        *[_second_total(report, condition) for condition in ("clean", "noise")],
        "## What the confidence figure is worth",
        "Every run carries a confidence. This table takes all runs on the control sites, in all five conditions, and "
        "asks how many of their feet were right.",
        _table(
            ["Confidence of the run", "Feet in such runs", "Feet that were right"],
            [
                [row.band, f"{row.feet:,}", "-" if row.right_percent is None else f"{row.right_percent:.1f} %"]
                for row in report.confidence
            ],
            "lrr",
        ),
        "## Projection error",
        "The maths is done on a flat plane centered on the site, and lengths are taken on the ellipsoid. This is the "
        "largest difference between the two over the four sides of a square, for a small site and for the largest "
        "one allowed, with the raster's own UTM grid beside it.",
        _table(
            ["Latitude", "Side", "Site plane", "UTM grid", "Bow of a straight side"],
            [
                [
                    f"{row.latitude} N",
                    f"{row.side_ft:,} ft",
                    f"{row.plane_ppm:.3f} ppm",
                    f"{row.grid_ppm:.0f} ppm",
                    f"{row.bow_in:.1f} in",
                ]
                for row in report.projection
            ],
            "lrrrr",
        ),
        "One ppm is a thousandth of a foot in 1,000 ft. The bow is how far a side drawn straight in degrees lies from "
        "one drawn straight on the plane, at its middle.",
        f"Worst case in one line: with noise, holes, trees and buildings together, {worst['wrong_percent']:.1f} % of "
        f"the feet are wrong and {worst['undecided_percent']:.1f} % of the outline is handed to the estimator, against "
        f"{clean['wrong_percent']:.1f} % and {clean['undecided_percent']:.1f} % on clean ground.",
    ]
    return "\n\n".join(parts) + "\n"


def _moved_in_short(report: Report) -> str:
    middle, most = report.moved_changes
    return (
        f"Moving an outline on real ground {_moved_by()} to one side changes its total by {middle:.1f} % or less in "
        f"half of {len(report.moved) * MOVES} cases, and by {most:.1f} % at most."
    )


def _second_total(report: Report, condition: str) -> str:
    rows = [row for row in report.second if row.condition == condition]
    known = sum(row.known_ft for row in rows)
    wrong = sum(row.missed_ft + row.extra_ft for row in rows)
    return f"All twelve, {TITLES[condition].lower()}: {100 * wrong / known:.1f} % wrong."


def _control_cells(row: ControlRow) -> list[str]:
    return [
        row.name,
        f"{row.known_ft:,}",
        f"{row.measured_ft:,}",
        _signed(row.difference_ft),
        _percent(row.percent),
        f"{row.undecided_ft:,}",
        f"{row.missed_ft:,}",
        f"{row.extra_ft:,}",
        row.note,
    ]


def _real_cells(row: RealRow) -> list[str]:
    return [
        row.name,
        row.surveyed,
        f"{row.second_ft:,}",
        f"{row.measured_ft:,}",
        _signed(row.difference_ft),
        _percent(row.percent),
        f"{row.undecided_ft:,}",
        f"{row.both_ft:,}",
        f"{row.water_fenced} %",
        row.note,
    ]


def _moved_cells(row: MovedRow) -> list[str]:
    return [
        row.name,
        f"{row.drawn_ft:,}",
        f"{min(row.moved_ft):,}",
        f"{max(row.moved_ft):,}",
        _percent(row.largest_percent),
        f"{min(row.undecided_ft):,} to {max(row.undecided_ft):,}",
        f"{row.turned_ft:,}",
    ]


def _signed(value: int) -> str:
    return f"{value:+,}" if value else "0"


def _percent(value: float | None) -> str:
    return "-" if value is None else f"{value:+.1f} %" if value else "0.0 %"


def _table(heads: Sequence[str], rows: Sequence[Sequence[str]], align: str = "") -> str:
    marks = ["---:" if side == "r" else "---" for side in align or "l" * len(heads)]
    lines = [heads, marks, *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


if __name__ == "__main__":
    sys.exit(main())
