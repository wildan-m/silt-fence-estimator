"""The plan an estimator edits.

A plan is not a loose set of lines. It cuts every ring into stretches that touch end to end, and each stretch is
fence, no fence or undecided. So the three always add up to the outline, and nothing can fall out of the total
without somebody seeing where it went.

Distances are feet clockwise from the first corner of a ring, to a tenth of a foot. They are written the way a
survey does it: 3+25 is 325 ft from the start.
"""

import math
from collections.abc import Iterable, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from silt_fence_estimator.units import whole_feet

Decision = Literal["fence", "none", "undecided"]
FenceType = Literal["standard", "wire", "super"]

SHORTEST_FT = 1.0
SAME_PLACE_FT = 0.05


class PlanError(ValueError):
    """The plan does not hold together. Says where."""


class Stretch(BaseModel):
    """One piece of a ring. `to_ft` is past the ring's length when the piece runs over the first corner."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ring: int = Field(ge=0, le=200)
    from_ft: float = Field(ge=0, le=100_000, allow_inf_nan=False)
    to_ft: float = Field(gt=0, le=200_000, allow_inf_nan=False)
    decision: Decision
    fence_type: FenceType = "standard"

    @property
    def length_ft(self) -> float:
        return round(self.to_ft - self.from_ft, 1)

    @property
    def listed_ft(self) -> int:
        """What the run list shows and the price is worked out from."""
        return whole_feet(self.length_ft)


class Totals(BaseModel):
    """Sums of the listed whole feet, so that the list adds up on paper."""

    fence_ft: int
    undecided_ft: int
    none_ft: int
    runs: int
    undecided_stretches: int


class Change(BaseModel):
    """One thing that is different between two plans, in words a person can check on the map."""

    ring: int
    from_ft: float
    to_ft: float
    what: Literal["decision", "type", "cut", "join"]
    before: str
    after: str


def checked(stretches: Iterable[Stretch], ring_lengths_ft: Sequence[float]) -> tuple[Stretch, ...]:
    """The same plan in order, or a refusal that says where it breaks. Every ring must be covered exactly once."""
    tidy = sorted(
        (
            stretch.model_copy(update={"from_ft": round(stretch.from_ft, 1), "to_ft": round(stretch.to_ft, 1)})
            for stretch in stretches
        ),
        key=lambda stretch: (stretch.ring, stretch.from_ft),
    )
    for ring, length in enumerate(ring_lengths_ft):
        here = [stretch for stretch in tidy if stretch.ring == ring]
        if not here:
            raise PlanError(f"{ring_name(ring)} has no stretches.")
        for stretch in here:
            if stretch.length_ft < SHORTEST_FT:
                raise PlanError(f"The stretch at {station(stretch.from_ft)} is shorter than {SHORTEST_FT:g} ft.")
            if stretch.from_ft >= length:
                raise PlanError(f"{station(stretch.from_ft)} is past the end of {ring_name(ring).lower()}.")
        for stretch, following in zip(here, [*here[1:], here[0]], strict=True):
            start = following.from_ft + (length if following is here[0] else 0)
            if abs(stretch.to_ft - start) > SAME_PLACE_FT:
                kind = "a gap" if stretch.to_ft < start else "an overlap"
                raise PlanError(f"There is {kind} at {station(stretch.to_ft % length)} on {ring_name(ring).lower()}.")
    if any(stretch.ring >= len(ring_lengths_ft) for stretch in tidy):
        raise PlanError("A stretch belongs to a ring the site does not have.")
    return tuple(tidy)


def totals(stretches: Iterable[Stretch]) -> Totals:
    listed = {"fence": 0, "undecided": 0, "none": 0}
    count = {"fence": 0, "undecided": 0, "none": 0}
    for stretch in stretches:
        listed[stretch.decision] += stretch.listed_ft
        count[stretch.decision] += 1
    return Totals(
        fence_ft=listed["fence"],
        undecided_ft=listed["undecided"],
        none_ft=listed["none"],
        runs=count["fence"],
        undecided_stretches=count["undecided"],
    )


def station(feet: float) -> str:
    """Survey notation: 325.4 ft from the start is 3+25."""
    whole = whole_feet(feet)
    return f"{whole // 100}+{whole % 100:02d}"


def ring_name(ring: int) -> str:
    return "The outline" if ring == 0 else f"Hole {ring}"


def changes(before: Sequence[Stretch], after: Sequence[Stretch], ring_lengths_ft: Sequence[float]) -> list[Change]:
    """What somebody did, worked out from the two plans and never taken from the browser's word."""
    found: list[Change] = []
    for ring, length in enumerate(ring_lengths_ft):
        old, new = ([s for s in plan if s.ring == ring] for plan in (before, after))
        cuts_before, cuts_after = _cuts(old, length), _cuts(new, length)
        pieces = _pieces(_merged(cuts_before, cuts_after), length)
        for what in ("decision", "type"):
            parts: list[Change] = []
            for start, end in pieces:
                was, now = _at(old, (start + end) / 2, length), _at(new, (start + end) / 2, length)
                pair = (was.decision, now.decision) if what == "decision" else (_type(was), _type(now))
                if pair[0] == pair[1] or (what == "type" and was.decision != now.decision):
                    continue
                last = parts[-1] if parts else None
                if last and abs(last.to_ft - start) <= SAME_PLACE_FT and (last.before, last.after) == pair:
                    parts[-1] = last.model_copy(update={"to_ft": end})
                else:
                    parts.append(Change(ring=ring, from_ft=start, to_ft=end, what=what, before=pair[0], after=pair[1]))
            found += parts
        touched = [(change.from_ft, change.to_ft) for change in found if change.ring == ring]
        found += _only_cut(cuts_before, cuts_after, touched, ring, length, old, new)
    return found


def _type(stretch: Stretch) -> str:
    return stretch.fence_type if stretch.decision == "fence" else "-"


def _only_cut(
    before: list[float],
    after: list[float],
    touched: list[tuple[float, float]],
    ring: int,
    length: float,
    old: list[Stretch],
    new: list[Stretch],
) -> list[Change]:
    """Splits and joins that changed no decision: cut lines that came or went inside one answer."""

    def near(place: float, places: Iterable[float]) -> bool:
        return any(_apart(place, other, length) <= SAME_PLACE_FT for other in places)

    edges = [edge for span in touched for edge in span]
    found = []
    for place in after:
        if not near(place, before) and not near(place, edges):
            answer = _at(new, place + 0.2, length).decision
            found.append(Change(ring=ring, from_ft=place, to_ft=place, what="cut", before=answer, after=answer))
    for place in before:
        if not near(place, after) and not near(place, edges):
            answer = _at(old, place + 0.2, length).decision
            found.append(Change(ring=ring, from_ft=place, to_ft=place, what="join", before=answer, after=answer))
    return found


def _apart(one: float, other: float, length: float) -> float:
    gap = abs(one - other) % length
    return min(gap, length - gap)


def _cuts(stretches: Sequence[Stretch], length: float) -> list[float]:
    """Where one stretch ends and the next begins. A ring in one piece has no cut."""
    return [] if len(stretches) == 1 else sorted(round(stretch.from_ft % length, 1) for stretch in stretches)


def _merged(one: Iterable[float], other: Iterable[float]) -> list[float]:
    places: list[float] = []
    for place in sorted((*one, *other)):
        if not places or place - places[-1] > SAME_PLACE_FT:
            places.append(place)
    return places


def _pieces(cuts: list[float], length: float) -> list[tuple[float, float]]:
    if not cuts:
        return [(0.0, length)]
    return [(a, b) for a, b in zip(cuts, [*cuts[1:], round(cuts[0] + length, 1)], strict=True)]


def _at(stretches: Sequence[Stretch], place: float, length: float) -> Stretch:
    place = math.fmod(place, length)
    for stretch in stretches:
        if stretch.from_ft <= place < stretch.to_ft or stretch.from_ft <= place + length < stretch.to_ft:
            return stretch
    return min(stretches, key=lambda stretch: _apart(stretch.from_ft, place, length))
