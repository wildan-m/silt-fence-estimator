"""Puts a site through the measuring step and holds the result against an answer from somewhere else."""

import math
import zlib
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from pyproj import CRS, Proj

from silt_fence_estimator.accuracy.control import ControlSite, Heights, Stretch
from silt_fence_estimator.accuracy.disturb import disturbed
from silt_fence_estimator.method.boundary import Boundary, check
from silt_fence_estimator.method.ground import Ground, ground_from_heights
from silt_fence_estimator.method.measure import Measurement, measure
from silt_fence_estimator.method.plane import SitePlane
from silt_fence_estimator.method.rules import RULES, Rules
from silt_fence_estimator.method.runs import Decision
from silt_fence_estimator.sources.usgs import utm_zone_epsg

STEP_M = 0.1
MARGIN_M = 45


@dataclass(frozen=True)
class Raster:
    heights: Heights
    epsg: int
    west: float
    north: float


@dataclass(frozen=True)
class Score:
    """Feet are worked out by the report; everything here is meters."""

    known_m: float
    measured_m: float
    undecided_m: float
    missed_m: float  # water leaves there, and the tool said no fence
    extra_m: float  # water does not leave there, and the tool said fence
    perimeter_m: float

    @property
    def wrong_m(self) -> float:
        return self.missed_m + self.extra_m


def outline_of(site: ControlSite) -> Boundary:
    """The control outline laid down on the ellipsoid at the site's latitude."""
    plane = Proj(proj="tmerc", lat_0=site.lat, lon_0=site.lon, k=1, ellps="WGS84", units="m")
    turn = math.radians(site.turned_deg)
    rings = []
    for ring in site.rings:
        u, v = np.array([p[0] for p in ring]), np.array([p[1] for p in ring])
        lon, lat = plane(u * math.cos(turn) - v * math.sin(turn), u * math.sin(turn) + v * math.cos(turn), inverse=True)
        points = [(float(a), float(b)) for a, b in zip(lon, lat, strict=True)]
        rings.append([*points, points[0]])
    return check(rings)


def raster_of(site: ControlSite, condition: str = "clean", draw: int = 0) -> Raster:
    """The formula of the ground read at the cell centers of a 1 m UTM raster, then disturbed."""
    epsg = utm_zone_epsg(site.lon)
    grid = Proj(CRS.from_epsg(epsg))
    plane = Proj(proj="tmerc", lat_0=site.lat, lon_0=site.lon, k=1, ellps="WGS84", units="m")
    reach = max(math.hypot(*point) for point in site.rings[0]) + MARGIN_M
    east, north = grid(site.lon, site.lat)
    west, top, size = math.floor(east - reach), math.ceil(north + reach), 2 * math.ceil(reach) + 1
    centers = np.arange(size) + 0.5
    easts, norths = np.meshgrid(west + centers, top - centers)
    lon, lat = grid(easts, norths, inverse=True)
    x, y = plane(lon, lat)
    turn = math.radians(site.turned_deg)
    heights = site.ground(x * math.cos(turn) + y * math.sin(turn), -x * math.sin(turn) + y * math.cos(turn))
    seed = zlib.crc32(f"{site.key}/{condition}/{draw}".encode())
    return Raster(disturbed(np.asarray(heights), condition, seed), epsg, west, top)


def measure_control(
    site: ControlSite, condition: str = "clean", draw: int = 0, rules: Rules = RULES
) -> tuple[Measurement, Ground]:
    boundary, raster = outline_of(site), raster_of(site, condition, draw)
    plane = SitePlane.over(boundary.rings)
    ground = ground_from_heights(raster.heights, raster.epsg, raster.west, raster.north, 1.0, plane, rules)
    return measure(boundary, ground, rules), ground


def score_control(site: ControlSite, measurement: Measurement) -> Score:
    return score([line.length_m for line in measurement.lines], site.leaves, measurement)


def score(lengths_m: Sequence[float], known: Sequence[Stretch], measurement: Measurement) -> Score:
    """Compare in steps of 10 cm, so that a run in the wrong place counts even when the totals agree."""
    missed = extra = 0.0
    for ring, length in enumerate(lengths_m):
        at, step = _steps(length)
        right = _covered(at, length, [(s.from_m, s.to_m) for s in known if s.ring == ring])
        missed += float((right & _answered(measurement, ring, at, Decision.NONE)).sum()) * step
        extra += float((~right & _answered(measurement, ring, at, Decision.FENCE)).sum()) * step
    return Score(
        known_m=math.fsum(stretch.length_m for stretch in known),
        measured_m=measurement.total_m(Decision.FENCE),
        undecided_m=measurement.total_m(Decision.UNDECIDED),
        missed_m=missed,
        extra_m=extra,
        perimeter_m=math.fsum(lengths_m),
    )


def turned_round_m(first: Measurement, second: Measurement) -> float:
    """Meters that are fence in one and no fence in the other, for one outline measured in two places."""
    turned = 0.0
    for ring, line in enumerate(first.lines):
        at, step = _steps(line.length_m)
        for one, other in ((first, second), (second, first)):
            both = _answered(one, ring, at, Decision.FENCE) & _answered(other, ring, at, Decision.NONE)
            turned += float(both.sum()) * step
    return turned


def _steps(length_m: float) -> tuple[Heights, float]:
    count = max(1, round(length_m / STEP_M))
    return (np.arange(count) + 0.5) * length_m / count, length_m / count


def _answered(measurement: Measurement, ring: int, at_m: Heights, decision: Decision) -> NDArray[np.bool_]:
    spans = [(s.from_m, s.to_m) for s in measurement.stretches if s.ring == ring and s.decision is decision]
    return _covered(at_m, measurement.lines[ring].length_m, spans)


def _covered(at_m: Heights, length_m: float, spans: Sequence[tuple[float, float]]) -> NDArray[np.bool_]:
    inside = np.zeros(len(at_m), dtype=bool)
    for start, end in spans:
        inside |= (at_m >= start) & (at_m < end)
        inside |= at_m < end - length_m  # a stretch that runs over the first corner
    return inside
