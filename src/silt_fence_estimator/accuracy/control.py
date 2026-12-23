"""The reported control sites: made-up ground whose right answer follows from its geometry.

Nothing in this file calls the measuring code. Each site states its outline, a formula for its ground, and
the stretches where water leaves, worked out by hand from the two. The formulas are written out so that a
reader with a pencil can check them, and tests/test_control_sites.py checks them a second way by walking
each outline in one-centimeter steps over the formula of the ground.

The definition everybody works to, here and in the measuring code (see docs/method.md):

* water LEAVES where the ground just inside the line falls toward it, and the flow meets the line at
  10 degrees or more;
* below 10 degrees the water runs ALONG the line, and no fence is counted;
* ground that falls less than 0.6 percent in every direction is FLAT, and the only right answer there is
  "cannot tell".

Lengths are meters along a ring, measured clockwise from its first corner. Each site has its own axes:
u to the right and v up the page. The site is then turned by `turned_deg`, so that nothing lines up with the
rows and columns of the raster by luck.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Heights = NDArray[np.float64]
Point = tuple[float, float]
Ring = tuple[Point, ...]

RUNS_ALONG_BELOW_DEG = 10.0
_MEETS = math.radians(RUNS_ALONG_BELOW_DEG)


@dataclass(frozen=True)
class Stretch:
    """Part of a ring, in meters from its first corner. `to_m` may be past the end of the ring."""

    ring: int
    from_m: float
    to_m: float

    @property
    def length_m(self) -> float:
        return self.to_m - self.from_m


@dataclass(frozen=True)
class ControlSite:
    key: str
    name: str
    rings: tuple[Ring, ...]
    ground: Callable[[Heights, Heights], Heights]
    leaves: tuple[Stretch, ...]
    flat: tuple[Stretch, ...]
    turned_deg: float
    lat: float
    lon: float
    formula: str

    @property
    def leaves_m(self) -> float:
        return math.fsum(stretch.length_m for stretch in self.leaves)

    @property
    def flat_m(self) -> float:
        return math.fsum(stretch.length_m for stretch in self.flat)


def rectangle(left: float, bottom: float, right: float, top: float) -> Ring:
    """Clockwise from the top left corner, so the sides come in the order top, right, bottom, left."""
    return ((left, top), (right, top), (right, bottom), (left, bottom))


def slope(percent: float, toward_deg: float) -> Callable[[Heights, Heights], Heights]:
    """A tilted plane that falls `percent` toward a compass-like bearing: 0 is up the page, 90 is right."""
    across = percent / 100 * math.sin(math.radians(toward_deg))
    up = percent / 100 * math.cos(math.radians(toward_deg))
    return lambda u, v: 100.0 - across * u - up * v


def _square_plane() -> ControlSite:
    return ControlSite(
        key="plane-square",
        name="Tilted plane, square to the slope",
        rings=(rectangle(-60, -40, 60, 40),),
        ground=slope(4.0, 180),
        leaves=(Stretch(0, 200, 320),),
        flat=(),
        turned_deg=17,
        lat=33.60,
        lon=-83.40,
        formula="The plane falls 4 % square to the 120 m lower side. Water leaves over that side only: 120 m.",
    )


def _corner_plane() -> ControlSite:
    return ControlSite(
        key="plane-corner",
        name="Tilted plane, falling across a corner",
        rings=(rectangle(-55, -35, 55, 35),),
        ground=slope(3.0, 180 - 35),
        leaves=(Stretch(0, 110, 290),),
        flat=(),
        turned_deg=-28,
        lat=34.90,
        lon=-81.90,
        formula=(
            "The plane falls 3 % toward the lower right, 35 degrees off square. It meets the lower side at "
            "55 degrees and the right side at 35: 110 m + 70 m = 180 m."
        ),
    )


def _ridge() -> ControlSite:
    def ground(u: Heights, v: Heights) -> Heights:
        return 100.0 - 0.05 * np.abs(u) + 0.02 * v

    return ControlSite(
        key="ridge",
        name="Ridge that dips to one side",
        rings=(rectangle(-50, -30, 90, 30),),
        ground=ground,
        leaves=(Stretch(0, 140, 400),),
        flat=(),
        turned_deg=40,
        lat=35.70,
        lon=-82.30,
        formula=(
            "The crest runs up the page and dips 2 % downward; the flanks fall 5 %. Both 60 m ends are met at "
            "68 degrees and the 140 m lower side at 22: 60 + 140 + 60 = 260 m."
        ),
    )


def _valley() -> ControlSite:
    def ground(u: Heights, v: Heights) -> Heights:
        return 100.0 + 0.04 * np.abs(u - 10) + 0.025 * v

    return ControlSite(
        key="valley",
        name="Valley draining through one side",
        rings=(rectangle(-50, -45, 50, 45),),
        ground=ground,
        leaves=(Stretch(0, 190, 290),),
        flat=(),
        turned_deg=-12,
        lat=36.10,
        lon=-84.60,
        formula=(
            "Both flanks fall 4 % to a floor that dips 2.5 % downward. Water comes in over the sides and the top "
            "and leaves over the 100 m lower side, which it meets at 32 degrees: 100 m."
        ),
    )


_SADDLE_BEND = 0.0012
_SADDLE_TURN_DEG = 20.0


def _saddle_side(distance: float, facing_deg: float, start: float, end: float) -> tuple[float, float] | None:
    """Where water leaves over one straight side of a saddle, in meters along that side's own line.

    On z = k (u^2 - v^2) / 2 the flow at (u, v) is k (-u, v). Take a side that lies `distance` from the middle
    of the saddle and faces `facing_deg` (its outward direction, counted counterclockwise from u). A point t meters
    along it, clockwise from the foot of the perpendicular, sits at the angle b = atan(t / distance) from that
    perpendicular. Writing the flow in those terms, it meets the side at an angle A with

        sin A = -cos(2 * facing - b)

    so A is at least 10 degrees exactly where b lies within 80 degrees of (2 * facing - 180). That gives the
    two ends directly: t = distance * tan(b).
    """
    middle = math.remainder(2 * facing_deg - 180, 360)
    low = max(middle - (90 - RUNS_ALONG_BELOW_DEG), -89.999)
    high = min(middle + (90 - RUNS_ALONG_BELOW_DEG), 89.999)
    if low >= high:
        return None
    first = max(start, distance * math.tan(math.radians(low)))
    last = min(end, distance * math.tan(math.radians(high)))
    return (first, last) if last > first else None


def _saddle() -> ControlSite:
    half = 50.0
    outline = rectangle(-half, -half, half, half)
    turn = math.radians(_SADDLE_TURN_DEG)

    def ground(u: Heights, v: Heights) -> Heights:
        # The saddle is turned against the outline, so that each side is part leaving and part entering.
        a = u * math.cos(turn) + v * math.sin(turn)
        b = -u * math.sin(turn) + v * math.cos(turn)
        return 100.0 + _SADDLE_BEND * (a * a - b * b) / 2

    leaves = []
    for side, faces in enumerate((90.0, 0.0, -90.0, 180.0)):
        found = _saddle_side(half, faces - _SADDLE_TURN_DEG, -half, half)
        if found is not None:
            base = side * 2 * half + half
            leaves.append(Stretch(0, base + found[0], base + found[1]))
    return ControlSite(
        key="saddle",
        name="Saddle, turned against the outline",
        rings=(outline,),
        ground=ground,
        leaves=tuple(leaves),
        flat=(),
        turned_deg=5,
        lat=34.40,
        lon=-85.20,
        formula=(
            "z = k(a^2 - b^2)/2 with axes turned 20 degrees. The flow meets a side 50 m out at the angle A, "
            "sin A = -cos(2 x facing - b), with b = atan(t/50). Setting A = 10 degrees gives the ends of each run: "
            "t = 50 tan(b)."
        ),
    )


def _l_shape() -> ControlSite:
    corners: Ring = ((-60, 50), (0, 50), (0, 0), (60, 0), (60, -50), (-60, -50))
    return ControlSite(
        key="l-shape",
        name="L-shape on a tilted plane",
        rings=(corners,),
        ground=slope(5.0, 65),
        leaves=(Stretch(0, 0, 220),),
        flat=(),
        turned_deg=8,
        lat=32.80,
        lon=-83.90,
        formula=(
            "The plane falls 5 % toward the inner corner, 25 degrees above the right. The two sides facing up are "
            "met at 25 degrees and the two facing right at 65: 60 + 50 + 60 + 50 = 220 m."
        ),
    )


_ARC_STEP_DEG = 3
_ARC_RADIUS = 45.0


def _curved() -> ControlSite:
    """A half circle drawn as 60 chords of 3 degrees, closed by a straight side on the left."""
    corners = tuple(
        (
            _ARC_RADIUS * math.cos(math.radians(90 - step * _ARC_STEP_DEG)),
            _ARC_RADIUS * math.sin(math.radians(90 - step * _ARC_STEP_DEG)),
        )
        for step in range(180 // _ARC_STEP_DEG + 1)
    )
    chord = 2 * _ARC_RADIUS * math.sin(math.radians(_ARC_STEP_DEG / 2))
    # Chord number i faces 90 - 3 (i + 0.5) degrees. The ground falls toward -30 degrees. The chord is met at
    # 10 degrees or more when it faces within 80 degrees of that, so when it faces 50 degrees or less.
    met = [i for i in range(180 // _ARC_STEP_DEG) if abs(90 - _ARC_STEP_DEG * (i + 0.5) + 30) <= 80]
    return ControlSite(
        key="curved",
        name="Curved frontage, half circle",
        rings=(corners,),
        ground=slope(3.5, 120),
        leaves=(Stretch(0, met[0] * chord, (met[-1] + 1) * chord),),
        flat=(),
        turned_deg=-21,
        lat=33.10,
        lon=-81.10,
        formula=(
            "A half circle of 45 m radius drawn as 60 chords of 2 x 45 sin(1.5) = 2.356 m. The ground falls 30 "
            "degrees below the right, so chords facing up to 50 degrees above the right are met at 10 degrees or "
            "more: 47 chords = 110.7 m."
        ),
    )


def _hole() -> ControlSite:
    outer = rectangle(-65, -45, 65, 45)
    hole = rectangle(-30, -10, 10, 15)
    return ControlSite(
        key="hole",
        name="Site with a pond left out of it",
        rings=(outer, hole),
        ground=slope(4.5, 180 - 15),
        # Sides in order top 130, right 90, bottom 130, left 90. The hole: top 40, right 25, bottom 40, left 25.
        # The site lies outside the hole, so water leaves it into the hole over the hole's upper and left sides.
        leaves=(Stretch(0, 130, 350), Stretch(1, 0, 40), Stretch(1, 105, 130)),
        flat=(),
        turned_deg=33,
        lat=35.20,
        lon=-79.40,
        formula=(
            "The plane falls 4.5 %, 15 degrees to the right of straight down. It leaves over the lower side (130) and "
            "the right side (90, met at 15 degrees), and into the hole over its upper side (40) and left side (25): "
            "285 m."
        ),
    )


def _strip() -> ControlSite:
    return ControlSite(
        key="strip",
        name="Pipeline corridor, 600 m by 9 m",
        rings=(rectangle(-300, -4.5, 300, 4.5),),
        ground=slope(2.5, 180 - 5),
        leaves=(Stretch(0, 609, 1209),),
        flat=(),
        turned_deg=-37,
        lat=31.60,
        lon=-84.90,
        formula=(
            "The plane falls 2.5 %, 5 degrees off square to the corridor. The lower side is met at 85 degrees, the "
            "9 m ends at 5 (along): 600 m."
        ),
    )


def _dome() -> ControlSite:
    near, bend = 6.0, 0.002

    def ground(u: Heights, v: Heights) -> Heights:
        return 100.0 - bend * (u * u + v * v) / 2

    # On a dome the flow points straight away from the top. A side that passes d meters from the top is met at
    # the angle A with tan A = d / t, so it is met at 10 degrees or more within t = d / tan(10) of the foot.
    reach = near / math.tan(_MEETS)
    return ControlSite(
        key="dome",
        name="Round hill, top near one side",
        rings=(rectangle(-near, -45, 84, 45),),
        ground=ground,
        leaves=(Stretch(0, 0, 270), Stretch(0, 315 - reach, 315 + reach)),
        flat=(),
        turned_deg=26,
        lat=34.10,
        lon=-86.40,
        formula=(
            "Water runs straight away from the top. Three sides of 90 m pass well clear of it and are met steeply. "
            "The left side passes 6 m from the top and is met at 10 degrees or more within 6 / tan(10) = 34.0 m of "
            "the nearest point: 270 + 68.1 = 338.1 m."
        ),
    )


def _terrace() -> ControlSite:
    def ground(u: Heights, v: Heights) -> Heights:
        return 100.0 + 0.06 * np.minimum(v, 0.0) + 0.0 * u

    return ControlSite(
        key="terrace",
        name="Flat pad above a bank",
        rings=(rectangle(-50, -50, 50, 30),),
        ground=ground,
        leaves=(Stretch(0, 180, 280),),
        flat=(Stretch(0, 0, 130), Stretch(0, 330, 360)),
        turned_deg=-9,
        lat=32.20,
        lon=-81.60,
        formula=(
            "The upper 30 m is dead level, the lower 50 m falls 6 %. Water leaves over the 100 m lower side. Around "
            "the pad (100 + 30 + 30 = 160 m) the right answer is that nobody can tell."
        ),
    )


def _creek() -> ControlSite:
    def ground(u: Heights, v: Heights) -> Heights:
        # Falls 5 % from a crest on the upper side to a creek on the lower side, and rises again beyond both.
        fold = np.abs(np.mod(v + 40.0, 160.0) - 80.0)
        return 100.0 + 0.05 * (80.0 - fold) + 0.012 * u

    return ControlSite(
        key="creek",
        name="Creek on one side, crest on the other",
        rings=(rectangle(-60, -40, 60, 40),),
        ground=ground,
        leaves=(Stretch(0, 200, 400),),
        flat=(),
        turned_deg=14,
        lat=36.30,
        lon=-79.90,
        formula=(
            "The lower side lies in the bed of a creek: the ground inside falls 5 % to it, so the site drains into the "
            "creek over all 120 m. The upper side is a crest and sheds both ways. The creek runs left at 1.2 %, so "
            "the 80 m left side is met at 13.5 degrees: 200 m."
        ),
    )


def reported_control_sites() -> tuple[ControlSite, ...]:
    """The twelve sites in docs/accuracy.md. Committed before any threshold was tuned, and not changed since."""
    return (
        _square_plane(),
        _corner_plane(),
        _ridge(),
        _valley(),
        _saddle(),
        _l_shape(),
        _curved(),
        _hole(),
        _strip(),
        _dome(),
        _terrace(),
        _creek(),
    )
