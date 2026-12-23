"""The measuring step on ground made in the test, with answers from geometry."""

import math
from collections.abc import Callable
from dataclasses import replace

import numpy as np
import pytest

from silt_fence_estimator.accuracy.compare import (
    measure_control,
    outline_of,
    raster_of,
    score_control,
    turned_round_m,
)
from silt_fence_estimator.accuracy.control import ControlSite, Stretch, rectangle, reported_control_sites, slope
from silt_fence_estimator.method.boundary import check
from silt_fence_estimator.method.decide import Way, Why
from silt_fence_estimator.method.gather import LEAST_M2, gathering_places
from silt_fence_estimator.method.ground import ground_from_heights
from silt_fence_estimator.method.measure import Measurement, drained_m2, measure
from silt_fence_estimator.method.plane import Array, LonLat, SitePlane
from silt_fence_estimator.method.rules import RULES
from silt_fence_estimator.method.runs import Decision, cheapest_reading
from silt_fence_estimator.units import feet

Heights = Callable[[Array, Array], Array]


def site(
    ground: Heights, outline: tuple[tuple[tuple[float, float], ...], ...] | None = None, **changes: float
) -> ControlSite:
    """A 120 x 80 m site on any ground, far from every reported one."""
    made = ControlSite(
        key="made-here",
        name="Made here",
        rings=outline or (rectangle(-60, -40, 60, 40),),
        ground=ground,
        leaves=(),
        flat=(),
        turned_deg=0.0,
        lat=36.2,
        lon=-79.1,
        formula="",
    )
    return replace(made, **changes)  # type: ignore[arg-type]


def fence_ft(measurement: Measurement) -> float:
    return feet(measurement.total_m(Decision.FENCE))


def undecided_ft(measurement: Measurement) -> float:
    return feet(measurement.total_m(Decision.UNDECIDED))


@pytest.mark.parametrize("control", reported_control_sites(), ids=lambda control: control.key)
def test_control_sites_on_clean_ground(control: ControlSite) -> None:
    """Closed-form answers. Missed and extra feet are counted apart, so a run in the wrong place cannot pass."""
    measurement, _ = measure_control(control)
    score = score_control(control, measurement)
    assert score.wrong_m <= 0.03 * score.perimeter_m
    assert score.undecided_m == pytest.approx(control.flat_m, abs=0.03 * score.perimeter_m + 1)


def test_stretches_cover_every_ring_exactly_once() -> None:
    hole = rectangle(-20, -10, 15, 12)
    measurement, _ = measure_control(site(slope(5, 200), (rectangle(-60, -40, 60, 40), hole)), "all")
    for line in measurement.lines:
        on_ring = [stretch for stretch in measurement.stretches if stretch.ring == line.number]
        assert math.fsum(stretch.length_m for stretch in on_ring) == pytest.approx(line.length_m, abs=1e-6)
        for before, after in zip(on_ring, [*on_ring[1:], on_ring[0]], strict=True):
            assert before.to_m % line.length_m == pytest.approx(after.from_m % line.length_m, abs=1e-6)


# ---- the same site described another way must measure the same


TILT = slope(4, 160)  # leaves over the bottom and the right side, at 20 degrees to the left and right sides
TOLERANCE_FT = 3.5  # one station


def test_moving_and_turning_a_site_changes_nothing() -> None:
    totals = [
        fence_ft(measure_control(site(TILT, turned_deg=turn, lat=lat, lon=lon))[0])
        for turn, lat, lon in ((0, 36.2, -79.1), (17, 36.2, -79.1), (90, 30.4, -87.9), (203, 47.8, -120.3))
    ]
    assert totals == pytest.approx([totals[0]] * len(totals), abs=TOLERANCE_FT)
    assert totals[0] == pytest.approx(feet(200), abs=TOLERANCE_FT)


def _totals(rings: list[list[LonLat]], heights: Array, epsg: int, west: float, north: float) -> tuple[float, float]:
    boundary = check(rings)
    ground = ground_from_heights(heights, epsg, west, north, 1.0, SitePlane.over(boundary.rings))
    measurement = measure(boundary, ground)
    return fence_ft(measurement), undecided_ft(measurement)


@pytest.mark.parametrize("change", ["reversed", "other first corner", "extra vertices"])
def test_drawing_order_and_extra_vertices_change_nothing(change: str) -> None:
    made = site(TILT)
    raster = raster_of(made, "noise")
    ring = list(outline_of(made).rings[0])
    if change == "reversed":
        other = ring[::-1]
    elif change == "other first corner":
        other = ring[2:] + ring[:2]
    else:
        other = []
        for start, end in zip(ring, [*ring[1:], ring[0]], strict=True):
            other += [start, ((2 * start[0] + end[0]) / 3, (2 * start[1] + end[1]) / 3)]
    want = _totals([[*ring, ring[0]]], raster.heights, raster.epsg, raster.west, raster.north)
    got = _totals([[*other, other[0]]], raster.heights, raster.epsg, raster.west, raster.north)
    assert got == pytest.approx(want, abs=TOLERANCE_FT)


# ---- gaps, spikes and flat ground, each with its own rule


def _measured(made: ControlSite, change: Callable[[Array], None]) -> Measurement:
    raster, boundary = raster_of(made), outline_of(made)
    change(raster.heights)
    ground = ground_from_heights(
        raster.heights, raster.epsg, raster.west, raster.north, 1.0, SitePlane.over(boundary.rings)
    )
    return measure(boundary, ground)


def _middle_of_bottom(made: ControlSite, heights: Array) -> tuple[int, int]:
    """Row and column of the middle of the lower side: the site is not turned, 40 m below the middle."""
    middle = heights.shape[0] // 2
    return middle + 40, middle


def test_a_hole_in_the_data_is_undecided_and_says_so() -> None:
    made = site(slope(6, 180))

    def cut(heights: Array) -> None:
        row, column = _middle_of_bottom(made, heights)
        heights[row - 8 : row + 9, column - 10 : column + 11] = np.nan

    measurement = _measured(made, cut)
    undecided = [s for s in measurement.stretches if s.decision is Decision.UNDECIDED]
    assert [stretch.why for stretch in undecided] == [Why.MISSING]
    assert 15 <= undecided[0].length_m <= 25
    assert measurement.total_m(Decision.FENCE) == pytest.approx(120 - undecided[0].length_m, abs=1.5)


def test_a_building_on_the_line_is_undecided_and_its_height_is_reported() -> None:
    made = site(slope(6, 180))

    def build(heights: Array) -> None:
        row, column = _middle_of_bottom(made, heights)
        heights[row - 5 : row + 6, column - 7 : column + 7] += 5.0

    measurement = _measured(made, build)
    undecided = [s for s in measurement.stretches if s.decision is Decision.UNDECIDED]
    assert [stretch.why for stretch in undecided] == [Why.OBJECT]
    assert undecided[0].above_m == pytest.approx(5.0, abs=0.6)


def test_a_lone_tree_changes_nothing() -> None:
    made = site(slope(6, 180))

    def plant(heights: Array) -> None:
        row, column = _middle_of_bottom(made, heights)
        heights[row - 1 : row + 2, column - 1 : column + 2] += 8.0

    measurement = _measured(made, plant)
    assert measurement.total_m(Decision.FENCE) == pytest.approx(120, abs=1.5)
    assert measurement.total_m(Decision.UNDECIDED) == 0


def test_a_road_bank_is_ground_and_not_an_object() -> None:
    """A bank at 2 to 1, as steep as earth is graded, must not be set aside."""
    made = site(lambda u, v: np.asarray(100 + 0 * u + 0.5 * np.clip(v + 40, -6, 0) + 0.02 * v))
    measurement, ground = measure_control(made)
    assert not ground.set_aside.any()
    assert measurement.total_m(Decision.FENCE) == pytest.approx(120, abs=1.5)


def test_flat_ground_is_undecided() -> None:
    measurement, _ = measure_control(site(slope(0.4, 180)), "clean")
    assert {(stretch.way, stretch.why) for stretch in measurement.stretches} == {(Way.UNKNOWN, Why.FLAT)}
    assert measurement.total_m(Decision.UNDECIDED) == pytest.approx(400, abs=0.1)


def test_no_ground_at_all_is_undecided_and_not_an_error() -> None:
    measurement = _measured(site(TILT), lambda heights: heights.fill(np.nan))
    assert {stretch.why for stretch in measurement.stretches} == {Why.MISSING}


def test_a_creek_just_inside_the_line_takes_the_water_out_over_it() -> None:
    """Both sides fall to the line: the folded reading, not the average of the two, has to decide."""
    made = site(lambda u, v: np.asarray(100 + 0.06 * np.abs(v + 40) + 0.002 * u))
    measurement, _ = measure_control(made)
    bottom = [s for s in measurement.stretches if s.decision is Decision.FENCE]
    assert [stretch.why for stretch in bottom] == [Why.CHANNEL]
    assert measurement.total_m(Decision.FENCE) == pytest.approx(120, abs=2)


def test_reasons_are_never_plain_text() -> None:
    measurement, _ = measure_control(site(TILT), "all")
    assert all(isinstance(why, Why) for why in measurement.verdict.why)
    assert all(isinstance(way, Way) for way in measurement.verdict.way)


# ---- joining


def _prices(answers: str, sure: float = 3.0) -> Array:
    """One meter per letter: f is fence, n is no fence, ? cannot be read."""
    table = {"n": (0.0, sure, 1.3), "f": (sure, 0.0, 1.3), "?": (3.0, 3.0, 0.0)}
    return np.array([table[letter] for letter in answers])


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        ("n" * 30 + "f" * 4 + "n" * 30, "n" * 64),  # a clear flip under 5 m goes
        ("n" * 30 + "f" * 6 + "n" * 30, "n" * 30 + "f" * 6 + "n" * 30),  # from 5 m on it stays
        ("f" * 30 + "??" + "f" * 30, "f" * 62),  # a gap of two meters is read across
        ("f" * 30 + "?" * 5 + "f" * 30, "f" * 30 + "?" * 5 + "f" * 30),  # one of five is not
        ("f" * 10 + "n" * 40 + "f" * 10, "f" * 10 + "n" * 40 + "f" * 10),  # a run over the first corner is one run
    ],
)
def test_the_joining_rule(answers: str, expected: str) -> None:
    assert "".join("nf?"[label] for label in cheapest_reading(_prices(answers), RULES)) == expected


def test_a_run_says_how_much_of_it_was_read_otherwise() -> None:
    made = site(slope(6, 180))

    def cut(heights: Array) -> None:
        row, column = _middle_of_bottom(made, heights)
        heights[row - 4 : row + 4, column - 2 : column + 2] = np.nan
        heights[row - 8 : row, column - 5 : column + 5] = np.nan

    fence = [s for s in _measured(made, cut).stretches if s.decision is Decision.FENCE]
    if len(fence) == 1:
        assert fence[0].unread_inside_m > 0
    else:
        assert any(s.decision is Decision.UNDECIDED for s in _measured(made, cut).stretches)


# ---- how much of the site drains to a run


def test_all_the_water_of_a_tilted_site_leaves_over_its_lower_side() -> None:
    made = site(slope(5, 180))
    measurement, ground = measure_control(made)
    boundary = outline_of(made)
    drained = drained_m2(boundary, ground, measurement.stations)
    assert drained.sum() == pytest.approx(boundary.area_m2, rel=0.01)
    lower = np.isclose(measurement.stations.outward[:, 1], -1, atol=0.01)
    assert drained[lower].sum() == pytest.approx(boundary.area_m2, rel=0.05)


def test_a_gully_narrower_than_a_run_is_marked_as_a_gathering_place() -> None:
    """A gully 4 m wide down the middle of a tilted site takes in half of it and leaves over the lower side."""
    made = site(lambda u, v: np.asarray(100 + 0.05 * v + 0.02 * np.abs(u) - 0.5 * np.clip(1 - np.abs(u) / 2, 0, 1)))
    measurement, ground = measure_control(made)
    drained = drained_m2(outline_of(made), ground, measurement.stations)
    [place] = gathering_places(measurement.lines, measurement.stations, drained)
    assert place.at_m == pytest.approx(120 + 80 + 60, abs=3)  # the middle of the lower side
    assert place.area_m2 > LEAST_M2


def test_an_even_slope_has_no_gathering_place() -> None:
    made = site(slope(5, 180), lat=33.3)
    measurement, ground = measure_control(made)
    drained = drained_m2(outline_of(made), ground, measurement.stations)
    assert gathering_places(measurement.lines, measurement.stations, drained) == []


def test_turned_round_feet_are_fence_in_one_answer_and_no_fence_in_the_other() -> None:
    """The same outline on ground that falls to the bottom, and to the top: each 120 m side is fence once."""
    down, up, level = (measure_control(site(ground))[0] for ground in (slope(4, 180), slope(4, 0), slope(0, 0)))
    assert turned_round_m(down, up) == pytest.approx(240, abs=2)
    assert turned_round_m(up, down) == turned_round_m(down, up)
    assert turned_round_m(down, down) == 0
    assert undecided_ft(level) == pytest.approx(feet(400), abs=TOLERANCE_FT)
    assert turned_round_m(down, level) == 0  # undecided is not turned round, it is asked


def test_progress_begins_at_once_and_never_goes_back() -> None:
    made, told = site(TILT), list[tuple[str, float]]()
    boundary, raster = outline_of(made), raster_of(made)
    plane = SitePlane.over(boundary.rings)
    ground = ground_from_heights(raster.heights, raster.epsg, raster.west, raster.north, 1.0, plane)
    measure(boundary, ground, progress=lambda step, share: told.append((step, share)))
    reading = [share for step, share in told if step == "reading"]
    assert told[0] == ("reading", 0.0)
    assert len(reading) >= len(RULES.reaches_m)
    assert reading == sorted(set(reading))
    assert told[len(reading) :] == [("joining", 0.0), ("joining", 1.0)]


def test_run_positions_are_measured_from_the_first_corner() -> None:
    made = site(slope(6, 180))
    made = replace(made, leaves=(Stretch(0, 200, 320),))  # top 120, right 80, bottom 120
    measurement, _ = measure_control(made)
    [run] = [s for s in measurement.stretches if s.decision is Decision.FENCE]
    assert [run.from_m, run.to_m] == pytest.approx([200, 320], abs=1.1)
    assert run.falls_out == pytest.approx(0.06, abs=0.002)
    assert run.certainty > 0.99
