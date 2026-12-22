"""The tuning set: other shapes on other ground, used to choose thresholds and never reported as results.

The thresholds in method/rules.py were chosen by looking at these sites and the TUNING clips in real.py only.
The reported sites were committed first and stayed out of sight until the thresholds were fixed.
"""

import math

import numpy as np

from silt_fence_estimator.accuracy.control import (
    RUNS_ALONG_BELOW_DEG,
    ControlSite,
    Heights,
    Ring,
    Stretch,
    rectangle,
    slope,
)
from silt_fence_estimator.accuracy.walk import stretches, walk

FLAT_BELOW = 0.006


def _site(key: str, name: str, rings: tuple[Ring, ...], ground, turned: float, lat: float, lon: float) -> ControlSite:  # type: ignore[no-untyped-def]
    leaves, flat = [], []
    for number, ring in enumerate(walk(rings, ground, RUNS_ALONG_BELOW_DEG, FLAT_BELOW)):
        leaves += [Stretch(number, a, b) for a, b in stretches(ring.at_m, ring.step_m, ring.leaves)]
        flat += [Stretch(number, a, b) for a, b in stretches(ring.at_m, ring.step_m, ring.flat)]
    return ControlSite(
        key, name, rings, ground, tuple(leaves), tuple(flat), turned, lat, lon, "Walked in 1 cm steps over the formula."
    )


def _polygon(*corners: tuple[float, float]) -> Ring:
    return corners


def _wavy(u: Heights, v: Heights) -> Heights:
    """Low swells 90 m apart on a gentle fall."""
    swell = 0.5 * np.sin(2 * np.pi * u / 90) * np.cos(2 * np.pi * v / 120)
    return np.asarray(100 - 0.02 * v - 0.015 * u + swell)


def _bent_creek(u: Heights, v: Heights) -> Heights:
    """A creek 3 m inside the lower side, with steeper far bank, running left."""
    across = v + 32
    return np.asarray(100 + np.where(across > 0, 0.035 * across, -0.08 * across) + 0.01 * u)


def _crest_line(u: Heights, v: Heights) -> Heights:
    return 100 - 0.03 * np.abs(v - 35) - 0.008 * u


def _bank(u: Heights, v: Heights) -> Heights:
    """A gentle pad whose lower edge breaks into a 25 per cent bank just outside the line."""
    return 100 + 0.012 * v + 0.004 * u + 0.25 * np.minimum(v + 41, 0)


def _ditch(u: Heights, v: Heights) -> Heights:
    """A roadside ditch, 6 m wide and 0.6 m deep, whose bed is the lower side of the site."""
    return np.asarray(100 + 0.02 * (v + 38) + 0.006 * u - np.maximum(0.6 - 0.2 * np.abs(v + 38), 0))


def _cone(u: Heights, v: Heights) -> Heights:
    return 100 - 0.06 * np.hypot(u - 10, v + 5)


def _bowl(u: Heights, v: Heights) -> Heights:
    return 100 + 0.0008 * ((u + 12) ** 2 + (v - 8) ** 2) / 2


def _twist(u: Heights, v: Heights) -> Heights:
    turn = math.radians(35)
    a, b = u * math.cos(turn) + v * math.sin(turn), -u * math.sin(turn) + v * math.cos(turn)
    return 100 + 0.0009 * a * b


def tuning_control_sites() -> tuple[ControlSite, ...]:
    hexagon = _polygon((-50, 10), (-20, 48), (30, 44), (58, 0), (22, -46), (-34, -40))
    trapezoid = _polygon((-60, 35), (45, 35), (70, -35), (-75, -35))
    tee = _polygon((-65, 45), (65, 45), (65, 5), (20, 5), (20, -45), (-20, -45), (-20, 5), (-65, 5))
    kite = _polygon((0, 55), (40, 5), (0, -65), (-35, 0))
    circle = tuple(
        (38 * math.cos(math.radians(90 - 5 * i)), 38 * math.sin(math.radians(90 - 5 * i))) for i in range(72)
    )
    return (
        _site("t-gentle", "Hexagon, 1.6 % fall", (hexagon,), slope(1.6, 200), 11, 33.2, -84.1),
        _site("t-steep", "T-shape, 9 % fall", (tee,), slope(9.0, 150), -33, 35.5, -83.0),
        _site("t-circle", "Circle, 3 % fall", (circle,), slope(3.0, 75), 0, 32.0, -82.0),
        _site("t-corridor", "Corridor 320 m by 14 m", (rectangle(-160, -7, 160, 7),), slope(3.0, 165), 52, 31.0, -86.0),
        _site(
            "t-hole",
            "Trapezoid with a hole",
            (trapezoid, rectangle(-15, -12, 18, 12)),
            slope(4.0, 220),
            -19,
            34.7,
            -80.6,
        ),
        _site("t-swells", "Low swells", (rectangle(-75, -55, 75, 55),), _wavy, 29, 33.9, -81.4),
        _site("t-creek", "Creek 3 m inside one side", (rectangle(-60, -35, 60, 35),), _bent_creek, -7, 35.9, -85.6),
        _site("t-crest", "Crest along one side", (rectangle(-60, -35, 60, 35),), _crest_line, 24, 34.2, -84.6),
        _site("t-bank", "Pad above a bank", (rectangle(-55, -40, 55, 40),), _bank, 16, 32.6, -83.3),
        _site("t-ditch", "Ditch on the line", (rectangle(-60, -38, 60, 38),), _ditch, -27, 35.1, -84.9),
        _site("t-cone", "Cone, kite outline", (kite,), _cone, -41, 36.0, -81.0),
        _site("t-bowl", "Bowl", (hexagon,), _bowl, 3, 30.9, -84.0),
        _site("t-twist", "Twisted saddle", (trapezoid,), _twist, -14, 33.4, -82.7),
    )
