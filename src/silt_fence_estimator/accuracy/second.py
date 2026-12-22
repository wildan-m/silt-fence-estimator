"""The second method: let water run over the raster and count where it crosses the outline.

Every cell sends one unit of water to its lower neighbours. On ground that falls evenly, the units that leave
through one metre of line are the sine of the angle at which the flow meets it, so the 10 degree rule of the
measuring method becomes a count: water leaves where more than sin(10 degrees) units a metre go out, net of
what comes in, averaged over a window along the line.

It shares nothing with the measuring method but the raster, the outline and that definition. It has no idea of
missing ground, objects or doubt: it always answers.
"""

import math
from dataclasses import dataclass

import numpy as np

from silt_fence_estimator.method.boundary import Boundary
from silt_fence_estimator.method.flow import crossing, gathered, inside_site, route
from silt_fence_estimator.method.ground import Ground, Mask
from silt_fence_estimator.method.plane import Array
from silt_fence_estimator.method.rules import RULES
from silt_fence_estimator.method.stations import Stations

WINDOW_M = 11.0


@dataclass(frozen=True)
class SecondOpinion:
    leaves: Mask  # one answer per station
    water_m2: Array  # area of the site whose water leaves at each station, net

    def feet_of_fence_m(self, stations: Stations) -> float:
        return float(stations.covers_m[self.leaves].sum())


def second_opinion(boundary: Boundary, ground: Ground, stations: Stations) -> SecondOpinion:
    routing = route(ground.heights)
    units = crossing(routing, ground, boundary, stations, np.ones_like(ground.heights))
    site_m2 = inside_site(ground, boundary).astype(np.float64) * ground.cell_m**2
    water = crossing(routing, ground, boundary, stations, gathered(routing, site_m2))
    per_metre = _averaged(units * ground.cell_m, stations)
    return SecondOpinion(per_metre >= math.sin(math.radians(RULES.runs_along_below_deg)), water)


def _averaged(amounts: Array, stations: Stations) -> Array:
    """Amount per metre of line within half a window either way, round each ring."""
    result = np.zeros(len(amounts))
    for ring in np.unique(stations.ring):
        here = np.flatnonzero(stations.ring == ring)
        half = min(round(WINDOW_M / 2 - 0.5), (len(here) - 1) // 2)
        near = (np.arange(len(here))[:, None] + np.arange(-half, half + 1)) % len(here)
        result[here] = amounts[here][near].sum(axis=1) / stations.covers_m[here][near].sum(axis=1)
    return np.asarray(np.round(result, 9))
