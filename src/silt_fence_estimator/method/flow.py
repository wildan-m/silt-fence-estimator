"""Where water goes over a raster, cell by cell: hollows filled first, then every cell passed on downhill.

Two jobs use this. The desk uses it to say how much of the site drains to a run of fence. The accuracy report
uses it as a second opinion on real ground, because it finds the crossing places in an entirely different way:
it never looks at the slope at the line, only at where the water ends up.

Hollows are filled by the priority flood of Barnes, Lehman and Mulla (2014), with a tiny slope toward the
outlet. Each cell then drains along its steepest descent, shared between the two nearest neighbours by angle
(D-infinity, Tarboton 1997).
"""

import heapq
import math
from dataclasses import dataclass

import numpy as np
import shapely

from silt_fence_estimator.method.boundary import Boundary
from silt_fence_estimator.method.ground import Ground, Mask
from silt_fence_estimator.method.plane import Array
from silt_fence_estimator.method.stations import Stations

SMOOTH_CELLS = 5
TILT_M = 1e-5  # added per cell across a filled hollow, so that it still drains to its outlet
NEIGHBOURS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
# The eight triangles around a cell, each as its straight neighbour and its diagonal one.
FACETS = np.array(
    [
        ((0, 1), (-1, 1)),
        ((-1, 0), (-1, 1)),
        ((-1, 0), (-1, -1)),
        ((0, -1), (-1, -1)),
        ((0, -1), (1, -1)),
        ((1, 0), (1, -1)),
        ((1, 0), (1, 1)),
        ((0, 1), (1, 1)),
    ]
)


@dataclass(frozen=True)
class Routing:
    """Where each cell sends its water: one of eight triangles, and the share that goes to the diagonal."""

    order: np.ndarray  # cells from the highest to the lowest, flattened
    facet: np.ndarray  # -1 where a cell sends nothing on
    diagonal: Array


def route(heights: Array, smooth_cells: int = SMOOTH_CELLS) -> Routing:
    surface = np.round(_smoothed(fill_gaps(heights), smooth_cells), 6)
    filled = fill_hollows(surface)
    facet, diagonal = _steepest(filled)
    return Routing(np.argsort(-filled, axis=None, kind="stable"), facet, diagonal)


def crossing(routing: Routing, ground: Ground, boundary: Boundary, stations: Stations, carried: Array) -> Array:
    """Net amount of `carried` that leaves the site at every station. Below zero where more comes in."""
    inside = inside_site(ground, boundary)
    amounts = np.zeros(len(stations.x))
    for part in (0, 1):
        share = routing.diagonal if part else 1 - routing.diagonal
        a, b = np.nonzero((routing.facet >= 0) & (share > 0))
        step = FACETS[routing.facet[a, b], part]
        c, d = a + step[:, 0], b + step[:, 1]
        crosses = inside[a, b] != inside[c, d]
        a, b, c, d = a[crosses], b[crosses], c[crosses], d[crosses]
        amount = np.where(inside[a, b], 1.0, -1.0) * share[a, b] * carried[a, b]
        x, y = (ground.x[a, b] + ground.x[c, d]) / 2, (ground.y[a, b] + ground.y[c, d]) / 2
        for chunk in range(0, len(x), 2000):
            some = slice(chunk, chunk + 2000)
            apart = (x[some, None] - stations.x) ** 2 + (y[some, None] - stations.y) ** 2
            np.add.at(amounts, np.argmin(apart, axis=1), amount[some])
    return np.asarray(np.round(amounts, 6))


def gathered(routing: Routing, source: Array) -> Array:
    """How much of `source` passes through each cell, its own share included."""
    width = source.shape[1]
    totals: list[float] = source.astype(float).ravel().tolist()
    facets: list[int] = routing.facet.ravel().tolist()
    shares: list[float] = routing.diagonal.ravel().tolist()
    jumps = [(int(a * width + b), int(c * width + d)) for (a, b), (c, d) in FACETS]
    for cell in routing.order.tolist():
        if facets[cell] < 0:
            continue
        straight, diagonal = jumps[facets[cell]]
        share, water = shares[cell], totals[cell]
        if share < 1:
            totals[cell + straight] += water * (1 - share)
        if share > 0:
            totals[cell + diagonal] += water * share
    return np.array(totals).reshape(source.shape)


def inside_site(ground: Ground, boundary: Boundary) -> Mask:
    rings = [np.column_stack(ground.plane.to_plane(*np.array(ring).T)) for ring in boundary.rings]
    outline = shapely.Polygon(rings[0], rings[1:])
    shapely.prepare(outline)
    return np.asarray(shapely.contains_xy(outline, ground.x, ground.y))


def fill_gaps(heights: Array) -> Array:
    """Stretch a smooth skin over cells without a value, from the ground around them."""
    missing = np.isnan(heights)
    if not missing.any():
        return heights
    if missing.all():
        raise ValueError("there is no ground in this clip at all")
    known, skin = ~missing, np.where(missing, 0.0, heights)
    while not known.all():
        total, count = _around(np.where(known, skin, 0.0)), _around(known.astype(float))
        reached = ~known & (count > 0)
        skin[reached] = total[reached] / count[reached]
        known = known | reached
    for _ in range(300):
        skin = np.where(missing, _around(skin) / _around(np.ones_like(skin)), skin)
    return skin


def _around(field: Array) -> Array:
    padded = np.pad(field, 1)
    return np.asarray(padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:])


def _smoothed(field: Array, cells: int) -> Array:
    if cells < 2:
        return field
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(field, cells // 2, mode="edge"), (cells, cells))
    return np.asarray(windows.mean(axis=(-1, -2)))


def fill_hollows(surface: Array) -> Array:
    """Raise every hollow to the level at which it spills, working inward from the edge of the raster."""
    rows, columns = surface.shape
    level: list[list[float]] = surface.tolist()
    seen = [[False] * columns for _ in range(rows)]
    queue: list[tuple[float, int, int]] = []
    for row in range(rows):
        for column in range(columns):
            if row in (0, rows - 1) or column in (0, columns - 1):
                queue.append((level[row][column], row, column))
                seen[row][column] = True
    heapq.heapify(queue)
    while queue:
        height, row, column = heapq.heappop(queue)
        for down, right in NEIGHBOURS:
            r, c = row + down, column + right
            if 0 <= r < rows and 0 <= c < columns and not seen[r][c]:
                seen[r][c] = True
                if level[r][c] <= height:
                    level[r][c] = height + TILT_M
                heapq.heappush(queue, (level[r][c], r, c))
    return np.array(level)


def _steepest(surface: Array) -> tuple[np.ndarray, Array]:
    """The triangle each cell drains across, and how far round toward its diagonal, from 0 to 1."""
    rows, columns = surface.shape
    padded = np.pad(surface, 1, constant_values=np.inf)

    def shifted(step: np.ndarray) -> Array:
        return padded[1 + step[0] : 1 + step[0] + rows, 1 + step[1] : 1 + step[1] + columns]

    steepest = np.zeros(surface.shape)
    facet = np.full(surface.shape, -1)
    toward = np.zeros(surface.shape)
    for number, (straight, corner) in enumerate(FACETS):
        beside, diagonal = shifted(straight), shifted(corner)
        with np.errstate(invalid="ignore"):
            first, second = surface - beside, beside - diagonal
            angle, slope = np.arctan2(second, first), np.hypot(first, second)
            slope = np.where(angle < 0, first, slope)
            slope = np.where(angle > math.pi / 4, (surface - diagonal) / math.sqrt(2), slope)
        angle = np.clip(np.nan_to_num(angle), 0, math.pi / 4)
        slope = np.round(np.where(np.isfinite(slope), slope, -1.0), 12)
        better = slope > steepest
        steepest = np.where(better, slope, steepest)
        facet = np.where(better, number, facet)
        toward = np.where(better, np.round(angle / (math.pi / 4), 9), toward)
    return facet, toward
