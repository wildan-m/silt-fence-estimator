"""The picture of the ground: hill shading and contour lines, both made here from the site's own elevation."""

import io
import math
from typing import Any

import contourpy
import numpy as np
from PIL import Image
from shapely import LineString

from silt_fence_estimator.method.flow import fill_gaps
from silt_fence_estimator.method.ground import read_geotiff
from silt_fence_estimator.method.plane import Array, grid_projection
from silt_fence_estimator.units import feet

INTERVALS_FT = (0.5, 1, 2, 5, 10, 20, 50)
MOST_LINES = 30
INDEX_EVERY = 5
GRAPHITE = 44
DARKEST = 150  # of 255, so that the lines drawn on top stay readable
SHORTEST_CONTOUR = 20  # points; a ring round one hummock says nothing on a plan


def draw_terrain(tiff: bytes) -> tuple[bytes, dict[str, Any]]:
    """A see-through PNG of the shading, and its corners and contour lines in degrees."""
    heights, epsg, west, north, cell = read_geotiff(tiff)
    grid = grid_projection(epsg)
    rows, columns = heights.shape
    east, south = west + columns * cell, north - rows * cell

    def degrees(x: Any, y: Any) -> tuple[Any, Any]:
        lon, lat = grid(x, y, inverse=True)
        return lon, lat

    corners = [degrees(*corner) for corner in ((west, north), (east, north), (east, south), (west, south))]
    known = ~np.isnan(heights)
    if not known.any():
        blank = Image.new("LA", (2, 2), (0, 0))
        return _png(blank), {"corners": _rounded(corners), "interval_ft": 0, "contours": [], "low_ft": 0, "high_ft": 0}

    surface = _softened(fill_gaps(heights))
    lines_ft = feet(1.0) * surface
    low, high = float(lines_ft[known].min()), float(lines_ft[known].max())
    interval = next((step for step in INTERVALS_FT if (high - low) / step <= MOST_LINES), INTERVALS_FT[-1])
    x = west + (np.arange(columns) + 0.5) * cell
    y = north - (np.arange(rows) + 0.5) * cell
    masked = np.ma.array(lines_ft, mask=~known)
    maker = contourpy.contour_generator(x, y, masked)
    contours = []
    for number in range(math.ceil(low / interval), math.floor(high / interval) + 1):
        for piece in maker.lines(number * interval):
            assert isinstance(piece, np.ndarray)
            if len(piece) < SHORTEST_CONTOUR:
                continue
            thin = np.asarray(LineString(piece).simplify(0.25).coords)
            lon, lat = degrees(thin[:, 0], thin[:, 1])
            contours.append(
                {
                    "ft": round(number * interval, 1),
                    "index": number % INDEX_EVERY == 0,
                    "line": _rounded(zip(lon.tolist(), lat.tolist(), strict=True)),
                }
            )
    facts = {
        "corners": _rounded(corners),
        "interval_ft": interval,
        "contours": contours,
        "low_ft": round(low, 1),
        "high_ft": round(high, 1),
    }
    return _png(_shaded(surface, known, cell)), facts


def _rounded(points: Any) -> list[list[float]]:
    return [[round(float(lon), 7), round(float(lat), 7)] for lon, lat in points]


def _softened(surface: Array) -> Array:
    """Three passes of a three-cell average, near enough a bell curve one cell wide."""
    for _ in range(3):
        padded = np.pad(surface, 1, mode="edge")
        surface = np.asarray(
            np.lib.stride_tricks.sliding_window_view(padded, (3, 3)).mean(axis=(-1, -2)), dtype=np.float64
        )
    return surface


def _shaded(surface: Array, known: np.ndarray, cell: float) -> Image.Image:
    """Light from the north-west, 45 degrees up. Gentle ground is drawn steeper than it is, steep ground is not."""
    down, right = np.gradient(surface, cell)
    typical = float(np.percentile(np.hypot(down, right)[known], 90))
    lift = min(8.0, max(1.0, 0.35 / max(typical, 1e-3)))
    slope = np.arctan(lift * np.hypot(down, right))
    facing = np.arctan2(-right, down)
    light = np.sin(math.pi / 4) * np.cos(slope) + np.cos(math.pi / 4) * np.sin(slope) * np.cos(
        math.radians(315) - facing
    )
    level = math.sin(math.pi / 4)
    shadow = np.where(known, np.clip((level - light) / level, 0, 1) ** 0.85 * DARKEST, 0)
    picture = np.zeros((*surface.shape, 2), dtype=np.uint8)
    picture[..., 0] = GRAPHITE
    picture[..., 1] = (shadow / 3).astype(np.uint8) * 3  # steps nobody can see, and a file half the size
    size = (surface.shape[1] * 2, surface.shape[0] * 2)
    return Image.fromarray(picture, "LA").resize(size, Image.Resampling.BICUBIC)


def _png(picture: Image.Image) -> bytes:
    buffer = io.BytesIO()
    picture.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()
