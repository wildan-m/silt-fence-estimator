"""Feet, meters and acres. Lengths are held in meters inside the measuring code and shown in feet."""

import math

FEET_PER_METER = 1 / 0.3048  # the international foot, exact by definition
SQUARE_FEET_PER_ACRE = 43_560
SQUARE_METERS_PER_ACRE = SQUARE_FEET_PER_ACRE * 0.3048**2


def feet(meters: float) -> float:
    return meters * FEET_PER_METER


def meters(feet_: float) -> float:
    return feet_ * 0.3048


def acres(square_meters: float) -> float:
    return square_meters / SQUARE_METERS_PER_ACRE


def whole_feet(length_ft: float) -> int:
    """The length a run is listed and billed at: rounded to the nearest foot, halves up."""
    return math.floor(length_ft + 0.5)
