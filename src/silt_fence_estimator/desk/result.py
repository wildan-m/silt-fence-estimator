"""A finished measurement as it is stored and sent to the browser: feet, percents and plain reasons."""

from typing import Literal

import numpy as np
from pydantic import BaseModel

from silt_fence_estimator.desk.plan import Decision, Stretch, checked
from silt_fence_estimator.method.boundary import Boundary
from silt_fence_estimator.method.decide import Way, Why
from silt_fence_estimator.method.gather import gathering_places
from silt_fence_estimator.method.measure import Measurement
from silt_fence_estimator.method.plane import Array
from silt_fence_estimator.method.runs import Decision as Measured
from silt_fence_estimator.method.runs import MeasuredStretch
from silt_fence_estimator.units import feet

SQFT_PER_M2 = feet(1.0) ** 2


class Ring(BaseModel):
    """One ring to measure along: its corners, clockwise, and how far along each one is."""

    length_ft: float
    corners: list[tuple[float, float]]
    corner_ft: list[float]


class Finding(BaseModel):
    """What the tool found on one stretch. This is kept beside the plan and never edited."""

    ring: int
    from_ft: float
    to_ft: float
    decision: Decision
    why: Literal["slope", "channel", "bank", "crest", "missing", "object", "flat", "uneven"]
    reason: str
    falls_out: float  # percent, off the site
    falls_along: float  # percent, clockwise along the line
    confidence: int  # percent, 0 where nothing was decided
    read_otherwise_ft: int
    unread_ft: int


class Gather(BaseModel):
    ring: int
    at_ft: float
    sqft: int


class Drainage(BaseModel):
    """How much of the site drains across each step of a ring, in square feet."""

    step_ft: float
    sqft: list[int]


class Result(BaseModel):
    acres: float
    outline_ft: float
    rings: list[Ring]
    findings: list[Finding]
    gathers: list[Gather]
    drains: list[Drainage]
    roughness_in: float


def as_result(boundary: Boundary, measurement: Measurement, drained: Array) -> Result:
    rings = [
        Ring(
            length_ft=round(feet(line.length_m), 1),
            corners=[(round(lon, 8), round(lat, 8)) for lon, lat in line.corners],
            corner_ft=[round(feet(distance), 2) for distance in line.corner_m],
        )
        for line in measurement.lines
    ]
    return Result(
        acres=round(boundary.acres, 2),
        outline_ft=round(sum(ring.length_ft for ring in rings), 1),
        rings=rings,
        findings=_findings(measurement, rings),
        gathers=[
            Gather(ring=place.ring, at_ft=round(feet(place.at_m), 1), sqft=round(place.area_m2 * SQFT_PER_M2))
            for place in gathering_places(measurement.lines, measurement.stations, drained)
        ],
        drains=[_drainage(measurement, drained, number, ring) for number, ring in enumerate(rings)],
        roughness_in=round(feet(measurement.reading.roughness_m) * 12, 1),
    )


def first_plan(result: Result) -> tuple[Stretch, ...]:
    """The plan nobody has touched yet: exactly what was measured."""
    stretches = [
        Stretch(ring=found.ring, from_ft=found.from_ft, to_ft=found.to_ft, decision=found.decision)
        for found in result.findings
    ]
    return checked(stretches, [ring.length_ft for ring in result.rings])


def _findings(measurement: Measurement, rings: list[Ring]) -> list[Finding]:
    """Ends are rounded once for both neighbors, so that stretches still touch in feet."""
    found = []
    for number, ring in enumerate(rings):
        here = [stretch for stretch in measurement.stretches if stretch.ring == number]
        starts = [round(feet(stretch.from_m), 1) for stretch in here]
        ends = [*starts[1:], round(starts[0] + ring.length_ft, 1)]
        found += [_finding(s, a, b) for s, a, b in zip(here, starts, ends, strict=True)]
    return found


def _finding(stretch: MeasuredStretch, from_ft: float, to_ft: float) -> Finding:
    return Finding(
        ring=stretch.ring,
        from_ft=from_ft,
        to_ft=to_ft,
        decision=stretch.decision.value,
        why=stretch.why.value,
        reason=reason(stretch),
        falls_out=_tidy(stretch.falls_out),
        falls_along=_tidy(stretch.falls_along),
        confidence=0 if stretch.decision is Measured.UNDECIDED else min(99, round(100 * stretch.certainty)),
        read_otherwise_ft=round(feet(stretch.read_otherwise_m)),
        unread_ft=round(feet(stretch.unread_inside_m)),
    )


def _tidy(fall: float) -> float:
    return round(100 * fall, 1) + 0.0  # no minus zero


def reason(stretch: MeasuredStretch) -> str:
    """Why the tool says so, in a sentence an estimator would use."""
    out, along = abs(100 * stretch.falls_out), abs(100 * stretch.falls_along)
    match stretch.why:
        case Why.MISSING:
            return "No ground data here"
        case Why.OBJECT:
            return f"Something about {feet(stretch.above_m):.0f} ft high stands here"
        case Why.FLAT:
            return "Falls less than 0.6 %, too flat to tell"
        case Why.UNEVEN:
            return "The ground contradicts itself here"
        case Why.CHANNEL:
            return "Both sides fall to the line, water leaves along it"
        case Why.BANK:
            return f"Close to level inside, falls {out:.1f} % just past the line"
        case Why.CREST:
            return "The line is on a crest, the site falls away from it"
        case Why.SLOPE:
            if stretch.way is Way.LEAVES:
                return f"Ground falls {out:.1f} % off the site"
            if stretch.way is Way.ENTERS:
                return f"Ground falls {out:.1f} % into the site"
            return f"Water runs along the line, falling {along:.1f} %"


STEP_FT = 5.0


def _drainage(measurement: Measurement, drained: Array, number: int, ring: Ring) -> Drainage:
    """Added up in steps of about 5 ft, so the browser can say at once what drains to a run that was dragged."""
    stations = measurement.stations
    here = stations.ring == number
    steps = max(1, round(ring.length_ft / STEP_FT))
    size = ring.length_ft / steps
    slot = np.minimum((stations.at_m[here] * feet(1.0) / size).astype(int), steps - 1)
    sums = np.zeros(steps)
    np.add.at(sums, slot, drained[here] * SQFT_PER_M2)
    return Drainage(step_ft=round(size, 6), sqft=[round(value) for value in sums.tolist()])


def drains_to(stretch: Stretch, drains: list[Drainage]) -> int:
    """Square feet of the site that drain to a stretch: the most that leaves over any part of it.

    A stream that swings across the line leaves, comes back and leaves again, and is counted once. But a slope that
    drains to the first half of a fence is not canceled by water that comes in over the second.
    """
    ring = drains[stretch.ring]
    count, most, so_far = len(ring.sqft), 0.0, 0.0
    first, last = stretch.from_ft / ring.step_ft, stretch.to_ft / ring.step_ft
    for step in range(int(first), min(int(np.ceil(last)), int(first) + count + 1)):
        share = min(last, step + 1) - max(first, step)
        if share > 0:
            so_far = max(0.0, so_far + share * ring.sqft[step % count])
            most = max(most, so_far)
    return round(most)
