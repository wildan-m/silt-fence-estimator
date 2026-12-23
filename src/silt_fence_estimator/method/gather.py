"""Places where a lot of water crosses the line in a few feet: gullies, ditches, the low corner of a field.

Silt fence is meant for water that comes down in a sheet. Where it comes in a stream the fence needs a stone outlet,
or something else altogether, and a gully can be narrower than the shortest run. So these places are found from the
flow of water over the whole site and marked on the plan, apart from the runs and without changing any of them.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from silt_fence_estimator.method.plane import Array
from silt_fence_estimator.method.stations import RingLine, Stations
from silt_fence_estimator.units import SQUARE_METERS_PER_ACRE

WINDOW_M = 6.0
LEAST_M2 = SQUARE_METERS_PER_ACRE / 4  # what the design rule allows for 100 ft of fence, here within 20
AROUND_M = 60.0
STANDS_OUT = 3.0  # times the average of the line around it
APART_M = 15.0


@dataclass(frozen=True)
class Gathering:
    ring: int
    at_m: float
    area_m2: float  # how much of the site drains through the window around it


def gathering_places(lines: Sequence[RingLine], stations: Stations, drained_m2: Array) -> list[Gathering]:
    """The strongest first within each ring, and none closer than `APART_M` to a stronger one."""
    found = []
    for line in lines:
        here = np.flatnonzero(stations.ring == line.number)
        water, at, covers = drained_m2[here], stations.at_m[here], stations.covers_m[here]
        close, around = _within(water, WINDOW_M), _within(water, AROUND_M)
        usual = around / np.maximum(_within(covers, AROUND_M), 1e-9) * _within(covers, WINDOW_M)
        taken: list[int] = []
        for index in np.argsort(-close, kind="stable"):
            if close[index] < LEAST_M2:
                break
            apart = [min(gap := abs(at[index] - at[other]), line.length_m - gap) for other in taken]
            if close[index] >= STANDS_OUT * usual[index] and all(gap >= APART_M for gap in apart):
                taken.append(int(index))
        found += [Gathering(line.number, float(at[index]), float(close[index])) for index in sorted(taken)]
    return found


def _within(values: Array, window_m: float) -> Array:
    """Sum over a window centered on each station, round the ring. Stations are a meter apart, near enough."""
    count = len(values)
    half = min(round(window_m / 2), (count - 1) // 2)
    near = (np.arange(count)[:, None] + np.arange(-half, half + 1)) % count
    return np.asarray(np.round(values[near].sum(axis=1), 6))
