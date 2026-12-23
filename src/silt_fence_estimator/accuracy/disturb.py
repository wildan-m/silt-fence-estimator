"""The three ways real elevation data goes wrong, added to clean ground at stated levels.

The levels are part of the reported test and were committed with it. They are meant to be harsher than what
USGS accepts from a survey, not typical.
"""

import numpy as np
from numpy.typing import NDArray

Heights = NDArray[np.float64]

NOISE_M = 0.10
NOISE_ROLL_M = 8.0
GAP_SHARE = 0.08
GAP_RADIUS_M = (2.0, 7.0)
TREES_PER_HECTARE = 30
TREE_RADIUS_M = (1.0, 2.5)
TREE_HEIGHT_M = (2.0, 12.0)
BUILDINGS_PER_HECTARE = 2
BUILDING_SIDES_M = (12.0, 9.0)
BUILDING_HEIGHT_M = (4.0, 6.0)

LEVELS = {
    "clean": "No disturbance: the formula of the ground, read at 1 m cells.",
    "noise": (
        f"Every cell moved up or down at random, {NOISE_M * 100:.0f} cm RMS. Half the variance changes from cell "
        f"to cell, half rolls over about {NOISE_ROLL_M:.0f} m. USGS accepts 10 cm for a whole survey and 6 cm "
        "between neighbours on a smooth surface."
    ),
    "gaps": (
        f"Round holes {2 * GAP_RADIUS_M[0]:.0f} to {2 * GAP_RADIUS_M[1]:.0f} m across with no value, together "
        f"{GAP_SHARE * 100:.0f} % of the ground."
    ),
    "spikes": (
        f"{TREES_PER_HECTARE} trees per hectare, {TREE_HEIGHT_M[0]:.0f} to {TREE_HEIGHT_M[1]:.0f} m high and "
        f"{2 * TREE_RADIUS_M[0]:.0f} to {2 * TREE_RADIUS_M[1]:.0f} m wide, and buildings of {BUILDING_SIDES_M[0]:.0f} "
        f"x {BUILDING_SIDES_M[1]:.0f} m, {BUILDINGS_PER_HECTARE} per hectare, left standing in the data."
    ),
    "all": "Noise, spikes and gaps together.",
}
CONDITIONS = tuple(LEVELS)


def disturbed(heights: Heights, condition: str, seed: int, cell_m: float = 1.0) -> Heights:
    """A copy of the ground under one condition. The same seed always gives the same ground."""
    generator = np.random.Generator(np.random.PCG64(seed))
    result = heights.copy()
    if condition in ("noise", "all"):
        result += _noise(heights.shape, generator, cell_m)
    if condition in ("spikes", "all"):
        result = _spikes(result, generator, cell_m)
    if condition in ("gaps", "all"):
        result[_gaps(heights.shape, generator, cell_m)] = np.nan
    # Whole millimetres, so that the last bits of a random number never matter between two machines.
    return np.asarray(np.round(result, 3))


def _noise(shape: tuple[int, ...], generator: np.random.Generator, cell_m: float) -> Heights:
    grain = generator.standard_normal(shape)
    roll = _smooth(generator.standard_normal(shape), NOISE_ROLL_M / cell_m / 2.355)
    roll /= np.sqrt(np.mean(roll**2))
    return np.asarray(NOISE_M * np.sqrt(0.5) * (grain + roll))


def _smooth(field: Heights, sigma_cells: float) -> Heights:
    """Gaussian blur, one axis at a time, wrapping at the edges."""
    reach = int(np.ceil(4 * sigma_cells))
    offsets = np.arange(-reach, reach + 1)
    weights = np.exp(-0.5 * (offsets / sigma_cells) ** 2)
    weights /= weights.sum()
    result = field
    for axis in (0, 1):
        blurred = np.zeros_like(result)
        for offset, weight in zip(offsets, weights, strict=True):
            blurred += weight * np.roll(result, offset, axis=axis)
        result = blurred
    return result


def _gaps(shape: tuple[int, ...], generator: np.random.Generator, cell_m: float) -> NDArray[np.bool_]:
    rows, columns = np.indices(shape)
    holes = np.zeros(shape, dtype=bool)
    while holes.mean() < GAP_SHARE:
        row, column = generator.uniform(0, shape[0]), generator.uniform(0, shape[1])
        radius = generator.uniform(*GAP_RADIUS_M) / cell_m
        holes |= (rows - row) ** 2 + (columns - column) ** 2 <= radius**2
    return holes


def _spikes(heights: Heights, generator: np.random.Generator, cell_m: float) -> Heights:
    rows, columns = np.indices(heights.shape)
    hectares = heights.size * cell_m**2 / 10_000
    standing = np.zeros_like(heights)
    for _ in range(round(TREES_PER_HECTARE * hectares)):
        row, column = generator.uniform(0, heights.shape[0]), generator.uniform(0, heights.shape[1])
        radius = generator.uniform(*TREE_RADIUS_M) / cell_m
        height = generator.uniform(*TREE_HEIGHT_M)
        apart = ((rows - row) ** 2 + (columns - column) ** 2) / radius**2
        crown = np.where(apart <= 1, height * (1 - 0.5 * apart), 0.0)
        standing = np.maximum(standing, crown)
    for _ in range(round(BUILDINGS_PER_HECTARE * hectares)):
        row, column = generator.uniform(0, heights.shape[0]), generator.uniform(0, heights.shape[1])
        turned = generator.uniform(0, np.pi)
        height = generator.uniform(*BUILDING_HEIGHT_M)
        along = (columns - column) * np.cos(turned) + (rows - row) * np.sin(turned)
        across = -(columns - column) * np.sin(turned) + (rows - row) * np.cos(turned)
        inside = (np.abs(along) <= BUILDING_SIDES_M[0] / 2 / cell_m) & (
            np.abs(across) <= BUILDING_SIDES_M[1] / 2 / cell_m
        )
        standing = np.maximum(standing, np.where(inside, height, 0.0))
    return np.asarray(heights + standing)
