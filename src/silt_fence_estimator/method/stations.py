"""Points about a meter apart along the outline, each with the direction that leads off the site."""

import math
from dataclasses import dataclass

import numpy as np

from silt_fence_estimator.method.boundary import Boundary
from silt_fence_estimator.method.plane import Array, LonLat, SitePlane, geodesic_m
from silt_fence_estimator.method.rules import RULES, Rules


@dataclass(frozen=True)
class RingLine:
    """One ring as a line that can be measured along: where its corners are, in geodesic meters."""

    number: int
    corners: tuple[LonLat, ...]
    corner_m: tuple[float, ...]  # distance of each corner from the first, clockwise
    length_m: float

    @classmethod
    def of(cls, number: int, corners: tuple[LonLat, ...]) -> RingLine:
        distances, walked = [], 0.0
        for start, end in zip(corners, (*corners[1:], corners[0]), strict=True):
            distances.append(walked)
            walked += geodesic_m(start, end)
        return cls(number, corners, tuple(distances), walked)

    def at(self, distance_m: float) -> LonLat:
        """The point at a distance along the ring. Distances past the end carry on round."""
        distance = distance_m % self.length_m
        side = int(np.searchsorted(np.array(self.corner_m), distance, side="right")) - 1
        start, end = self.corners[side], self.corners[(side + 1) % len(self.corners)]
        side_end = self.corner_m[side + 1] if side + 1 < len(self.corner_m) else self.length_m
        length = side_end - self.corner_m[side]
        share = (distance - self.corner_m[side]) / length if length else 0.0
        return start[0] + share * (end[0] - start[0]), start[1] + share * (end[1] - start[1])

    def between(self, from_m: float, to_m: float) -> list[LonLat]:
        """The line from one distance to another, clockwise, with every corner on the way."""
        length = (to_m - from_m) % self.length_m or self.length_m
        points = [self.at(from_m)]
        passed = sorted(
            offset for corner in self.corner_m if 1e-6 < (offset := (corner - from_m) % self.length_m) < length - 1e-6
        )
        points.extend(self.at(from_m + offset) for offset in passed)
        points.append(self.at(from_m + length))
        return points


@dataclass(frozen=True)
class Stations:
    """All stations of a site, ring after ring, clockwise."""

    ring: np.ndarray  # which ring each belongs to
    at_m: Array  # distance from the ring's first corner, geodesic
    covers_m: Array  # how much of the outline each speaks for
    lon: Array
    lat: Array
    x: Array
    y: Array
    along: Array  # unit vector clockwise along the line, one row each
    outward: Array  # unit vector off the site


def lay_out(boundary: Boundary, plane: SitePlane, rules: Rules = RULES) -> tuple[list[RingLine], Stations]:
    """Every side gets its own stations, evenly spaced, so a corner always falls between two of them."""
    lines, parts = [], []
    for number, ring in enumerate(boundary.rings):
        line = RingLine.of(number, ring)
        lines.append(line)
        x, y = plane.to_plane(np.array([p[0] for p in ring]), np.array([p[1] for p in ring]))
        for side in range(len(ring)):
            after = (side + 1) % len(ring)
            step = np.array([x[after] - x[side], y[after] - y[side]])
            along = step / np.hypot(*step)
            outward = np.array([-along[1], along[0]]) * (1 if number == 0 else -1)
            side_end = line.corner_m[after] if after else line.length_m
            length = side_end - line.corner_m[side]
            count = max(1, math.floor(length / rules.station_every_m + 0.5))
            share = (np.arange(count) + 0.5) / count
            (lon_a, lat_a), (lon_b, lat_b) = ring[side], ring[after]
            parts.append(
                (
                    np.full(count, number),
                    line.corner_m[side] + share * length,
                    np.full(count, length / count),
                    lon_a + share * (lon_b - lon_a),
                    lat_a + share * (lat_b - lat_a),
                    x[side] + share * step[0],
                    y[side] + share * step[1],
                    np.tile(along, (count, 1)),
                    np.tile(outward, (count, 1)),
                )
            )
    joined = [np.concatenate(columns) for columns in zip(*parts, strict=True)]
    return lines, Stations(*joined)
