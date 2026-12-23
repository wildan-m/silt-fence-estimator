"""Moves one threshold at a time and scores the method on the tuning control sites, never on a reported one.

    uv run python tools/sweep.py            print the table
    uv run python tools/sweep.py --write    print it and put it in docs/tuning.md

Takes about a quarter of an hour. The table is the reason for most values in method/rules.py, so it is kept with them.
"""

import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np

from silt_fence_estimator.accuracy.compare import measure_control, score_control
from silt_fence_estimator.accuracy.disturb import CONDITIONS
from silt_fence_estimator.accuracy.tuning_sites import tuning_control_sites
from silt_fence_estimator.method.rules import RULES, Rules

DRAWS = 3
SITES = {site.key: site for site in tuning_control_sites()}
TRIED: tuple[tuple[str, tuple[object, ...]], ...] = (
    ("reaches_m", ((5.0,), (10.0,), (5.0, 7.0, 10.0), (5.0, 7.0, 10.0, 14.0, 20.0))),
    ("reaches_agree_within", (1.5, 2.0, 4.0)),
    ("fold_beyond", (2.0, 4.0, 1000.0)),
    ("fold_least", (0.0, 0.02, 0.05)),
    ("least_roughness_m", (0.01, 0.03)),
    ("least_ground_share", (0.35, 0.65)),
    ("most_certainty", (2.0, 4.0)),
    ("change_costs", (4.0, 12.0)),
    ("doubt_change_costs", (3.0, 6.0)),
    ("doubt_costs", (0.0, 0.2, 0.3)),
    ("doubt_spares", (0.3, 0.7)),
    ("flat_costs", (0.5, 2.0)),
    ("object_width_m", (9.0, 21.0)),
    ("object_side_slope", (0.35, 0.7)),
)


def score_one(job: tuple[str, str, int, Rules]) -> tuple[str, list[float]]:
    key, condition, draw, rules = job
    measurement, _ = measure_control(SITES[key], condition, draw, rules)
    score = score_control(SITES[key], measurement)
    return condition, [score.known_m, score.missed_m, score.extra_m, score.undecided_m, score.perimeter_m]


def totals(pool: ProcessPoolExecutor, rules: Rules) -> dict[str, tuple[float, float]]:
    """Wrong meters as a share of the right answer, and undecided meters as a share of the outline, by condition."""
    jobs = [(key, c, draw, rules) for key in SITES for c in CONDITIONS for draw in range(DRAWS if c != "clean" else 1)]
    sums = {condition: np.zeros(5) for condition in CONDITIONS}
    for condition, numbers in pool.map(score_one, jobs, chunksize=4):
        sums[condition] += numbers
    return {c: (100 * (s[1] + s[2]) / s[0], 100 * s[3] / s[4]) for c, s in sums.items()}


def row(name: str, value: str, result: dict[str, tuple[float, float]]) -> str:
    cells = [f"{wrong:.1f} / {undecided:.1f}" for wrong, undecided in result.values()]
    middle = [float(np.mean([pair[n] for pair in result.values()])) for n in (0, 1)]
    return f"| {name} | {value} | " + " | ".join(cells) + f" | {middle[0]:.2f} / {middle[1]:.2f} |"


def main() -> None:
    lines = [
        "| Threshold | Value | " + " | ".join(CONDITIONS) + " | mean |",
        "| --- | --- |" + " ---: |" * (len(CONDITIONS) + 1),
    ]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        lines.append(row("as committed", "", totals(pool, RULES)))
        print("\n".join(lines), flush=True)
        for name, values in TRIED:
            for value in values:
                shown = ", ".join(f"{v:g}" for v in value) if isinstance(value, tuple) else f"{value:g}"
                rules = replace(RULES, **{name: value})  # type: ignore[arg-type]
                lines.append(row(f"`{name}`", shown, totals(pool, rules)))
                print(lines[-1], flush=True)
    if "--write" in sys.argv:
        page = Path(__file__).parent.parent / "docs" / "tuning.md"
        page.parent.mkdir(exist_ok=True)
        page.write_text(INTRO + "\n".join(lines) + "\n", encoding="ascii")


INTRO = f"""# What the thresholds were chosen on

Written by `uv run python tools/sweep.py --write`. One threshold is moved at a time and the method is scored on
the {len(SITES)} tuning control sites in `src/silt_fence_estimator/accuracy/tuning_sites.py`. None of them appears in
[accuracy.md](accuracy.md), and no reported site appears here.

Each cell is wrong meters as a percent of the meters that need fence / undecided meters as a percent of the
outline. Wrong counts both ways: fence where none is needed, and none where it is. `clean` is one draw,
the other conditions are {DRAWS} draws each. Lower is better for both, and one usually buys the other.

"""

if __name__ == "__main__":
    main()
