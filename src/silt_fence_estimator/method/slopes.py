"""Which way the ground falls at every station, and how far that can be trusted.

At a station a flat sheet is laid through the cells around it, by weighted least squares, in axes that follow
the line: `along` it, clockwise, and `out` off the site. The tilt of the sheet says how much the ground falls
outward and how much it falls along the line.

How widely to read is a trade. A narrow reading follows the ground closely and is thrown by a few centimeters
of noise; a wide one is steady and cuts the corners off a creek. So the sheet is laid at several reaches, and
each station keeps the widest one that no narrower reading contradicts.

Where the two sides of the line clearly do not lie on one sheet, each side is read on its own. That is what a
creek, a ditch, a crest or the edge of a bank on the line looks like.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from silt_fence_estimator.method.ground import Ground, Mask
from silt_fence_estimator.method.plane import Array
from silt_fence_estimator.method.rules import RULES, Rules
from silt_fence_estimator.method.stations import Stations

BATCH = 400


@dataclass(frozen=True)
class Slope:
    """Meters of fall per meter at every station: outward, and clockwise along the line."""

    out: Array
    along: Array
    error: Array  # standard error of either

    @property
    def grade(self) -> Array:
        return np.asarray(np.hypot(self.out, self.along))


@dataclass(frozen=True)
class Reading:
    """What the ground says at every station, before anything is decided."""

    both: Slope  # one sheet across the line
    inside: Slope  # the ground of the site alone
    outside: Slope
    folded: Mask  # the two sides do not lie on one sheet
    lost: Array  # share of the ground lost on the worse side of the line
    lost_to_objects: Mask  # most of what is lost there is set aside, not missing
    above: Array  # height of what stands there, meters
    roughness_m: float  # how far the ground scatters around the sheets, over the whole site


def read_slopes(
    ground: Ground, stations: Stations, rules: Rules = RULES, progress: Callable[[float], None] | None = None
) -> Reading:
    count = len(stations.x)
    batches = [np.arange(start, min(start + BATCH, count)) for start in range(0, count, BATCH)]
    parts: list[list[_Reach]] = []
    done, all_cells = 0.0, len(batches) * sum(reach**2 for reach in rules.reaches_m)
    for batch in batches:
        parts.append([])
        for reach in rules.reaches_m:
            if progress:
                progress(done / all_cells)
            parts[-1].append(_read_at(ground, stations, batch, reach))
            done += reach**2
    reaches = [_Reach.joined([part[n] for part in parts]) for n in range(len(rules.reaches_m))]

    narrow = reaches[0]
    lost = narrow.lost.max(axis=1)
    worse = np.argmax(narrow.lost, axis=1)
    enough = lost <= 1 - rules.least_ground_share
    seen = float(np.median(narrow.spread[enough])) if enough.any() else 0.0
    roughness = round(max(seen, rules.least_roughness_m), 6)

    both = _widest(
        [r.both for r in reaches], [r.lost.max(axis=1) for r in reaches], rules.error_both_sides, roughness, rules
    )
    inside = _widest(
        [r.inside for r in reaches], [r.lost[:, 0] for r in reaches], rules.error_one_side, roughness, rules
    )
    outside = _widest(
        [r.outside for r in reaches], [r.lost[:, 1] for r in reaches], rules.error_one_side, roughness, rules
    )
    folded = (
        (np.abs(inside.out - both.out) > rules.fold_beyond * inside.error)
        | (np.abs(outside.out - both.out) > rules.fold_beyond * outside.error)
    ) & (np.abs(inside.out - outside.out) > rules.fold_least)
    standing = np.take_along_axis(narrow.standing, worse[:, None], axis=1)[:, 0]
    return Reading(both, inside, outside, folded, lost, standing > lost / 2, narrow.above, roughness)


@dataclass(frozen=True)
class _Reach:
    """The sheets at one reach. Each holds the outward and the along-line fall, one row per station."""

    both: Array
    inside: Array
    outside: Array
    spread: Array  # scatter of the cells around the common sheet, meters
    lost: Array  # share of the ground lost inside the line and outside it
    standing: Array  # the part of that which is set aside
    above: Array

    @classmethod
    def joined(cls, parts: list[_Reach]) -> _Reach:
        fields = ("both", "inside", "outside", "spread", "lost", "standing", "above")
        return cls(**{field: np.concatenate([getattr(part, field) for part in parts]) for field in fields})


def _read_at(ground: Ground, stations: Stations, batch: np.ndarray, reach: float) -> _Reach:
    half = int(np.ceil(reach / ground.cell_m)) + 1
    offsets = np.arange(-half, half + 1)
    down, right = (grid.ravel() for grid in np.meshgrid(offsets, offsets, indexing="ij"))
    row, column = ground.cell_of(stations.lon[batch], stations.lat[batch])
    rows = np.rint(row).astype(int)[:, None] + down
    columns = np.rint(column).astype(int)[:, None] + right
    height, width = ground.heights.shape
    on_raster = (rows >= 0) & (rows < height) & (columns >= 0) & (columns < width)
    # A cell beyond the edge of the clip counts as missing ground, placed where it would have been.
    near_rows, near_columns = np.clip(rows, 0, height - 1), np.clip(columns, 0, width - 1)
    dx = ground.x[near_rows, near_columns] + (columns - near_columns) * ground.cell_m - stations.x[batch, None]
    dy = ground.y[near_rows, near_columns] - (rows - near_rows) * ground.cell_m - stations.y[batch, None]
    along = dx * stations.along[batch, :1] + dy * stations.along[batch, 1:]
    out = dx * stations.outward[batch, :1] + dy * stations.outward[batch, 1:]

    weight = np.clip(1 - (along**2 + out**2) / reach**2, 0, None)
    has_value = on_raster & ~np.isnan(ground.heights[near_rows, near_columns])
    set_aside = has_value & ground.set_aside[near_rows, near_columns]
    usable = has_value & ~set_aside
    lost = _side_shares(weight, ~usable, out)
    standing = _side_shares(weight, set_aside, out)
    above = np.max(np.where(set_aside & (weight > 0), ground.above[near_rows, near_columns], 0.0), axis=1)

    heights = np.where(usable, ground.heights[near_rows, near_columns], 0.0)
    weight = weight * usable
    heights = heights - (np.sum(weight * heights, axis=1) / np.maximum(np.sum(weight, axis=1), 1e-12))[:, None]
    sheet = np.stack([np.ones_like(out), along, out], axis=-1)
    both, spread = _lay(sheet, heights, weight)
    inside, _ = _lay(sheet, heights, weight * (out < 0))
    outside, _ = _lay(sheet, heights, weight * (out >= 0))
    return _Reach(both, inside, outside, _steady(spread), _steady(lost), _steady(standing), _steady(above))


def _side_shares(weight: Array, lost: Mask, out: Array) -> Array:
    """The share of ground lost inside the line and outside it, one column each."""
    shares = []
    for side in (out < 0, out >= 0):
        whole = np.sum(weight * side, axis=1)
        shares.append(np.sum(weight * side * lost, axis=1) / np.maximum(whole, 1e-12))
    return np.stack(shares, axis=1)


def _lay(sheet: Array, heights: Array, weight: Array) -> tuple[Array, Array]:
    """Weighted least squares at every station at once, leaning away from cells far off the sheet.

    Returns the fall outward and along the line, and the scatter of the cells that were kept.
    """
    trust = weight
    lean = np.eye(3) * 1e-9
    answer = np.zeros((len(sheet), 3))
    off = heights
    for _ in range(4):
        square = np.einsum("sk,ski,skj->sij", trust, sheet, sheet) + lean
        right = np.einsum("sk,ski,sk->si", trust, sheet, heights)
        answer = np.linalg.solve(square, right[..., None])[..., 0]
        off = heights - np.einsum("ski,si->sk", sheet, answer)
        spread = np.maximum(1.4826 * _weighted_median(np.abs(off), weight), 0.03)
        ratio = off / (4.685 * spread[:, None])
        trust = weight * np.where(np.abs(ratio) < 1, (1 - ratio**2) ** 2, 0.0)
    scatter = np.sqrt(np.sum(trust * off**2, axis=1) / np.maximum(np.sum(trust, axis=1), 1e-12))
    return _steady(np.stack([-answer[:, 2], -answer[:, 1]], axis=1)), scatter


def _widest(falls: list[Array], lost: list[Array], factor: float, roughness: float, rules: Rules) -> Slope:
    """At every station, the widest reading that agrees with all narrower ones."""
    count = len(falls[0])
    errors = [factor * roughness / reach for reach in rules.reaches_m]
    usable = [share <= 1 - rules.least_ground_share for share in lost]
    picked = np.zeros(count, dtype=int)
    going = np.ones(count, dtype=bool)
    for wide in range(1, len(falls)):
        agrees = usable[wide].copy()
        for narrow in range(wide):
            apart = np.hypot(*(falls[wide] - falls[narrow]).T)
            agrees &= ~usable[narrow] | (apart <= rules.reaches_agree_within * errors[narrow])
        going &= agrees
        picked[going] = wide
    stacked = np.stack(falls)[picked, np.arange(count)]
    return Slope(stacked[:, 0], stacked[:, 1], np.asarray(np.array(errors)[picked]))


def _weighted_median(values: Array, weight: Array) -> Array:
    order = np.argsort(values, axis=1)
    ranked = np.take_along_axis(values, order, axis=1)
    summed = np.cumsum(np.take_along_axis(weight, order, axis=1), axis=1)
    half = summed[:, -1:] / 2
    return np.asarray(np.take_along_axis(ranked, np.argmax(summed >= half, axis=1)[:, None], axis=1)[:, 0])


def _steady(values: Array) -> Array:
    """Nine decimals: far finer than the data, and coarse enough that every machine lands on the same side."""
    return np.asarray(np.round(values, 9))
