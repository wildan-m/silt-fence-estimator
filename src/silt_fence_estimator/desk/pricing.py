"""From feet to dollars, in whole cents.

The rounding rule, in one place:

* every run is listed at its length rounded to the nearest foot, halves up, and those whole feet are what is
  priced, so the feet on the quote add up;
* prices are whole cents a foot, so a line is a whole number of cents without rounding;
* the extra for hard ground is a percent of the fence line of the feet it applies to; it is the only place where
  a fraction of a cent can appear, and it is rounded to the nearest cent, halves up;
* the minimum job price is compared after everything else, and the difference is shown as its own line.
"""

from collections.abc import Iterable, Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from silt_fence_estimator.desk.plan import FenceType, Stretch

FENCE_NAMES: dict[FenceType, str] = {
    "standard": "Silt fence",
    "wire": "Wire-backed silt fence",
    "super": "Super silt fence (chain link)",
}
SQFT_PER_ACRE = 43_560

Cents = Field(ge=0, le=100_000_00, strict=True)


class PriceBook(BaseModel):
    """One edition of the price list and the drainage rule. Editions are never changed, only followed by a new one."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    standard_per_ft: int = Cents
    wire_per_ft: int = Cents
    super_per_ft: int = Cents
    outlet_each: int = Cents
    gate_each: int = Cents
    mobilization: int = Cents
    minimum_job: int = Cents
    hard_ground_percent: int = Field(ge=0, le=300, strict=True)
    warn_about_area: bool = True
    standard_sqft_per_100ft: int = Field(ge=1_000, le=200_000, strict=True)
    backed_sqft_per_100ft: int = Field(ge=1_000, le=200_000, strict=True)

    def per_ft(self, fence_type: FenceType) -> int:
        return {"standard": self.standard_per_ft, "wire": self.wire_per_ft, "super": self.super_per_ft}[fence_type]

    def most_sqft(self, fence_type: FenceType, length_ft: float) -> float:
        """The largest area that may drain to a length of fence under the design rule."""
        per_100 = self.standard_sqft_per_100ft if fence_type == "standard" else self.backed_sqft_per_100ft
        return per_100 * length_ft / 100


# The two areas are the design rule read in the Tennessee handbook, see docs/method.md: a quarter acre to 100 ft of
# fence without backing, and one acre to 150 ft with backing.
FIRST_BOOK = PriceBook(
    standard_per_ft=365,
    wire_per_ft=540,
    super_per_ft=1475,
    outlet_each=185_00,
    gate_each=240_00,
    mobilization=325_00,
    minimum_job=1_200_00,
    hard_ground_percent=25,
    standard_sqft_per_100ft=SQFT_PER_ACRE // 4,
    backed_sqft_per_100ft=SQFT_PER_ACRE * 100 // 150,
)


class Extras(BaseModel):
    """What the estimator adds to the measured runs."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    outlets: int = Field(default=0, ge=0, le=200, strict=True)
    gates: int = Field(default=0, ge=0, le=200, strict=True)
    hard_ground_ft: int = Field(default=0, ge=0, le=100_000, strict=True)


class Line(BaseModel):
    kind: Literal["fence", "hard_ground", "outlet", "gate", "mobilization", "minimum"]
    label: str
    quantity: int
    unit: str
    each_cents: int | None
    total_cents: int


class Price(BaseModel):
    lines: list[Line]
    fence_ft: int
    total_cents: int


class PriceError(ValueError):
    """The numbers cannot be priced as they stand."""


def price(runs: Iterable[Stretch], extras: Extras, book: PriceBook) -> Price:
    feet: dict[FenceType, int] = {"standard": 0, "wire": 0, "super": 0}
    for run in runs:
        if run.decision == "fence":
            feet[run.fence_type] += run.listed_ft
    fence_ft = sum(feet.values())
    if extras.hard_ground_ft > fence_ft:
        raise PriceError(f"Hard ground is {extras.hard_ground_ft:,} ft, but there are only {fence_ft:,} ft of fence.")

    lines = [
        Line(
            kind="fence",
            label=FENCE_NAMES[kind],
            quantity=length,
            unit="ft",
            each_cents=book.per_ft(kind),
            total_cents=length * book.per_ft(kind),
        )
        for kind, length in feet.items()
        if length
    ]
    if extras.hard_ground_ft and book.hard_ground_percent:
        lines.append(
            Line(
                kind="hard_ground",
                label=f"Extra for hard ground, {book.hard_ground_percent} %",
                quantity=extras.hard_ground_ft,
                unit="ft",
                each_cents=None,
                total_cents=_hard_ground(feet, extras.hard_ground_ft, book),
            )
        )
    pieces: tuple[tuple[Literal["outlet", "gate"], str, int, int], ...] = (
        ("outlet", "Stone outlet", extras.outlets, book.outlet_each),
        ("gate", "Construction gate", extras.gates, book.gate_each),
    )
    for piece, label, count, each in pieces:
        if count:
            lines.append(
                Line(kind=piece, label=label, quantity=count, unit="each", each_cents=each, total_cents=count * each)
            )
    if book.mobilization:
        lines.append(
            Line(
                kind="mobilization",
                label="Mobilization",
                quantity=1,
                unit="job",
                each_cents=book.mobilization,
                total_cents=book.mobilization,
            )
        )
    total = sum(line.total_cents for line in lines)
    if total < book.minimum_job:
        lines.append(
            Line(
                kind="minimum",
                label="Up to the minimum job price",
                quantity=1,
                unit="job",
                each_cents=None,
                total_cents=book.minimum_job - total,
            )
        )
        total = book.minimum_job
    return Price(lines=lines, fence_ft=fence_ft, total_cents=total)


def _hard_ground(feet: Mapping[FenceType, int], hard_ft: int, book: PriceBook) -> int:
    """The feet of hard ground are spread over the fence types in proportion, then rounded once, halves up."""
    fence_cents = sum(length * book.per_ft(kind) for kind, length in feet.items())
    top = hard_ft * fence_cents * book.hard_ground_percent
    bottom = 100 * sum(feet.values())
    return (2 * top + bottom) // (2 * bottom)


def dollars(cents: int) -> str:
    return f"${cents // 100:,}.{cents % 100:02d}"
