"""One answer per station: does water leave here, come in, run along the line, or can nobody tell.

`room` is the heart of it: how far a station is from the 10 degree rule, counted in standard errors of its
slope. Above zero water leaves, below zero it does not, and near zero either could be true.
"""

import math
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from silt_fence_estimator.method.plane import Array
from silt_fence_estimator.method.rules import RULES, Rules
from silt_fence_estimator.method.slopes import Reading, Slope


class Way(StrEnum):
    LEAVES = "leaves"
    ENTERS = "enters"
    ALONG = "along"
    UNKNOWN = "unknown"


class Why(StrEnum):
    SLOPE = "slope"  # the ordinary case: one sheet, one direction
    CHANNEL = "channel"  # both sides fall to the line
    BANK = "bank"  # the site is close to level at the line, and the ground falls away beyond it
    CREST = "crest"  # both sides fall away from the line
    MISSING = "missing"  # no values in the data
    OBJECT = "object"  # something stands there
    FLAT = "flat"  # falls less than the survey can tell
    UNEVEN = "uneven"  # the stations contradict each other


@dataclass(frozen=True)
class Verdict:
    way: np.ndarray  # one Way per station
    why: np.ndarray  # one Why per station
    room: Array  # distance from the 10 degree rule in standard errors, above zero where water leaves
    falls_out: Array  # the outward fall that decided it
    falls_along: Array

    @property
    def leaves_chance(self) -> Array:
        """How likely it is that water leaves, if the slope errors are what the method believes they are."""
        return np.array([0.5 * (1 + math.erf(room / math.sqrt(2))) for room in self.room])


def judge(reading: Reading, rules: Rules = RULES) -> Verdict:
    """Apply the rules of docs/method.md to every station."""
    inside, outside = _room(reading.inside, rules), _room(reading.outside, rules)
    inside_is_clear = np.abs(inside) >= 1
    by_outside = reading.folded & ~inside_is_clear
    by_inside = reading.folded & inside_is_clear

    room = np.select([by_inside, by_outside], [inside, outside], _room(reading.both, rules))
    falls_out = np.select([by_inside, by_outside], [reading.inside.out, reading.outside.out], reading.both.out)
    falls_along = np.select([by_inside, by_outside], [reading.inside.along, reading.outside.along], reading.both.along)

    cosine, sine = rules.across
    way = np.array([Way.ALONG] * len(room), dtype=object)
    way[room > 0] = Way.LEAVES
    way[-falls_out * cosine - np.abs(falls_along) * sine > 0] = Way.ENTERS
    why = np.array([Why.SLOPE] * len(room), dtype=object)
    why[by_inside & (inside > 0) & (outside < 0) & (reading.outside.out < 0)] = Why.CHANNEL
    why[by_outside & (outside > 0)] = Why.BANK
    crest = by_inside & (inside < 0) & (reading.inside.out < 0) & (outside > 0)
    way[crest], why[crest] = Way.ALONG, Why.CREST

    grade = np.where(reading.folded, np.maximum(reading.inside.grade, reading.outside.grade), reading.both.grade)
    flat = grade < rules.flat_below
    way[flat], why[flat] = Way.UNKNOWN, Why.FLAT
    bare = reading.lost > 1 - rules.least_ground_share
    way[bare] = Way.UNKNOWN
    why[bare & reading.lost_to_objects] = Why.OBJECT
    why[bare & ~reading.lost_to_objects] = Why.MISSING
    return Verdict(way, why, np.round(np.where(way == Way.UNKNOWN, 0.0, room), 6), falls_out, falls_along)


def _room(slope: Slope, rules: Rules) -> Array:
    cosine, sine = rules.across
    return np.asarray((slope.out * cosine - np.abs(slope.along) * sine) / slope.error)
