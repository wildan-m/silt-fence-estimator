"""The ground under a site: one height per cell, with the gaps and the things that are not ground marked.

Nothing is filled in. A cell without a value stays without one, and a cell that holds a tree or a building is
set aside, so that the step after this can see how much real ground it is standing on.
"""

from dataclasses import dataclass

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.io import MemoryFile

from silt_fence_estimator.method.plane import Array, SitePlane, grid_projection
from silt_fence_estimator.method.rules import RULES, Rules

Mask = NDArray[np.bool_]


@dataclass(frozen=True)
class Ground:
    heights: Array  # meters, NaN where the survey has no value
    set_aside: Mask  # cells with a value that is not the ground: trees, buildings, pits
    above: Array  # how far each cell stands above the ground around it, meters
    x: Array  # cell centers in the site plane
    y: Array
    epsg: int
    west: float
    north: float
    cell_m: float
    plane: SitePlane

    @property
    def usable(self) -> Mask:
        return np.asarray(~np.isnan(self.heights) & ~self.set_aside)

    def cell_of(self, lon: Array, lat: Array) -> tuple[Array, Array]:
        """Row and column of a position, counted in cells, with 0.0 at the center of the first."""
        east, north = grid_projection(self.epsg)(lon, lat)
        column = (np.asarray(east) - self.west) / self.cell_m - 0.5
        row = (self.north - np.asarray(north)) / self.cell_m - 0.5
        return row, column


def read_geotiff(content: bytes) -> tuple[Array, int, float, float, float]:
    """Heights in meters, the EPSG code, the west and north edges and the cell size."""
    with MemoryFile(content) as memory, memory.open() as raster:
        if raster.crs is None or raster.crs.to_epsg() is None:
            raise ValueError("the elevation file does not say which grid it is on")
        shift = raster.transform
        if shift.b or shift.d or abs(shift.a + shift.e) > 1e-6:
            raise ValueError("the elevation file is turned or has uneven cells")
        stored = raster.read(1)
        heights = stored.astype(np.float64) * raster.scales[0] + raster.offsets[0]
        if raster.nodata is not None:
            heights[stored == raster.nodata] = np.nan
        return heights, int(raster.crs.to_epsg()), float(shift.c), float(shift.f), float(shift.a)


def ground_from_geotiff(content: bytes, plane: SitePlane, rules: Rules = RULES) -> Ground:
    return ground_from_heights(*read_geotiff(content), plane, rules)


def ground_from_heights(
    heights: Array, epsg: int, west: float, north: float, cell_m: float, plane: SitePlane, rules: Rules = RULES
) -> Ground:
    rows, columns = heights.shape
    east = west + (np.arange(columns) + 0.5) * cell_m
    norths = north - (np.arange(rows) + 0.5) * cell_m
    grid_east, grid_north = np.meshgrid(east, norths)
    lon, lat = grid_projection(epsg)(grid_east, grid_north, inverse=True)
    x, y = plane.to_plane(np.asarray(lon), np.asarray(lat))
    set_aside, above = _not_ground(heights, cell_m, rules)
    return Ground(heights, set_aside, above, x, y, epsg, west, north, cell_m, plane)


def _not_ground(heights: Array, cell_m: float, rules: Rules) -> tuple[Mask, Array]:
    """Mark what stands on the ground, by the shape of it: narrow, and steeper-sided than graded earth.

    For each width up to `object_width_m`, everything narrower than that is shaved off the surface (a gray
    opening) and compared with what was there. A thing that rises more than `object_step_m` plus
    `object_side_slope` times half its width has sides steeper than 2 to 1 and is not graded ground. The same
    test upside down, on small widths only, finds pits: single low readings, open manholes.
    """
    missing = np.isnan(heights)
    widest = round(rules.object_width_m / cell_m) // 2
    found = np.zeros(heights.shape, dtype=bool)
    shaved = heights
    for half in range(1, widest + 1):
        shaved = _spread(_shrink(heights, half, missing), half, missing)
        found |= heights - shaved > rules.object_step_m + rules.object_side_slope * half * cell_m
    above = np.where(missing, 0.0, heights - shaved)
    found = _take_the_skirt(found, above > rules.object_step_m)

    for half in range(1, round(rules.pit_width_m / cell_m) // 2 + 1):
        filled = _shrink(_spread(heights, half, missing), half, missing)
        found |= filled - heights > rules.object_step_m + rules.object_side_slope * half * cell_m
    return found & ~missing, above


def _take_the_skirt(found: Mask, raised: Mask) -> Mask:
    """The edge of a crown or a wall is lower than its top: take the raised cells that touch what was found."""
    for _ in range(2):
        padded = np.pad(found, 1)
        near = padded[:-2, 1:-1] | padded[2:, 1:-1] | padded[1:-1, :-2] | padded[1:-1, 2:]
        found = found | (near & raised)
    return found


def _shrink(field: Array, half: int, missing: Mask) -> Array:
    """The lowest value within `half` cells, leaving out cells without one."""
    return _over_window(np.where(missing, np.inf, field), half, np.inf, lowest=True)


def _spread(field: Array, half: int, missing: Mask) -> Array:
    """The highest value within `half` cells, leaving out cells without one."""
    return _over_window(np.where(missing, -np.inf, field), half, -np.inf, lowest=False)


def _over_window(field: Array, half: int, outside: float, *, lowest: bool) -> Array:
    for axis in (0, 1):
        room = [(0, 0), (0, 0)]
        room[axis] = (half, half)
        windows = np.lib.stride_tricks.sliding_window_view(
            np.pad(field, room, constant_values=outside), 2 * half + 1, axis=axis
        )
        field = windows.min(axis=-1) if lowest else windows.max(axis=-1)
    return field


def raster_version() -> str:
    return str(rasterio.__version__)
