"""Walks an outline in one-centimetre steps and applies the definition straight to the formula of the ground.

This is the second opinion on the formulas in control.py, and the source of the right answers for the tuning
sites, whose shapes are too irregular to be worked out by hand. It reads the formula, never a raster, and it
shares no code with the measuring step.
"""

import math
from collections.abc import Callable
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

Heights = NDArray[np.float64]
Rings = tuple[tuple[tuple[float, float], ...], ...]

STEP_M = 0.01
JUST_INSIDE_M = 1e-4


class Walk(NamedTuple):
    at_m: Heights
    step_m: Heights
    leaves: NDArray[np.bool_]
    flat: NDArray[np.bool_]


def walk(
    rings: Rings, ground: Callable[[Heights, Heights], Heights], along_below_deg: float, flat_below: float
) -> list[Walk]:
    """For every ring, clockwise from its first corner: does water leave, and is the ground flat, at each step."""
    walks = []
    for number, ring in enumerate(rings):
        sides, walked = [], 0.0
        for start, end in zip(ring, (*ring[1:], ring[0]), strict=True):
            length = math.dist(start, end)
            along = np.array([(end[0] - start[0]) / length, (end[1] - start[1]) / length])
            # Rings run clockwise, so the left hand points off the site. Around a hole it points into the site.
            outward = np.array([-along[1], along[0]]) * (1 if number == 0 else -1)
            steps = max(1, round(length / STEP_M))
            t = (np.arange(steps) + 0.5) * length / steps
            line = np.array(start)[:, None] + along[:, None] * t
            inside = line - outward[:, None] * JUST_INSIDE_M
            deeper = line - outward[:, None] * 2 * JUST_INSIDE_M
            ahead = along[:, None] * JUST_INSIDE_M
            falls_out = (ground(*deeper) - ground(*inside)) / JUST_INSIDE_M
            falls_along = (ground(*(inside - ahead)) - ground(*(inside + ahead))) / (2 * JUST_INSIDE_M)
            grade = np.hypot(falls_out, falls_along)
            flat = grade < flat_below
            meets = np.degrees(np.arcsin(np.clip(falls_out / np.maximum(grade, 1e-9), -1, 1)))
            sides.append(Walk(walked + t, np.full(steps, length / steps), (meets >= along_below_deg) & ~flat, flat))
            walked += length
        walks.append(Walk(*(np.concatenate(parts) for parts in zip(*sides, strict=True))))
    return walks


def stretches(at_m: Heights, step_m: Heights, holds: NDArray[np.bool_]) -> list[tuple[float, float]]:
    """Where a yes-or-no answer along a ring is yes, as from-to pairs in metres."""
    padded = np.concatenate([[False], holds, [False]])
    begins = np.flatnonzero(padded[1:] & ~padded[:-1])
    ends = np.flatnonzero(~padded[1:] & padded[:-1]) - 1
    return [(float(at_m[a] - step_m[a] / 2), float(at_m[b] + step_m[b] / 2)) for a, b in zip(begins, ends, strict=True)]
