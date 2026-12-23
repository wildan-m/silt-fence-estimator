"""The plan as the server sees it: whole rings, totals that add up, and changes it works out by itself."""

import json
from pathlib import Path
from typing import Any

import pytest

from silt_fence_estimator.desk.plan import Change, Decision, PlanError, Stretch, changes, checked, station, totals
from silt_fence_estimator.desk.result import Drainage, drains_to

# The browser works out the same figure while a run is dragged, and web/src/desk/plan.test.ts reads the same cases.
DRAINS = json.loads((Path(__file__).parent / "drains.json").read_text())


def cut(length: float, *pieces: tuple[float, float, Decision], ring: int = 0) -> list[Stretch]:
    assert pieces[-1][1] <= pieces[0][0] + length + 0.05
    return [Stretch(ring=ring, from_ft=a, to_ft=b, decision=decision) for a, b, decision in pieces]


PLAN = cut(400, (50, 150, "fence"), (150, 180, "undecided"), (180, 300, "none"), (300, 450, "fence"))


def test_a_ring_covered_once_is_accepted_and_put_in_order() -> None:
    assert checked(reversed(PLAN), [400]) == tuple(PLAN)


@pytest.mark.parametrize(
    ("pieces", "words"),
    [
        (((0, 100, "fence"), (110, 400, "none")), "There is a gap at 1+00 on the outline."),
        (((0, 100, "fence"), (90, 400, "none")), "There is an overlap at 1+00 on the outline."),
        (((0, 100, "fence"), (100, 390, "none")), "There is a gap at 3+90 on the outline."),
        (((0, 100, "fence"), (100, 100.5, "none"), (100.5, 400, "none")), "The stretch at 1+00 is shorter than 1 ft."),
        (((0, 400, "fence"), (450, 500, "none")), "4+50 is past the end of the outline."),
        ((), "The outline has no stretches."),
    ],
)
def test_a_plan_with_a_hole_in_it_is_refused_with_the_place(
    pieces: tuple[tuple[float, float, Decision], ...], words: str
) -> None:
    stretches = [Stretch(ring=0, from_ft=a, to_ft=b, decision=decision) for a, b, decision in pieces]
    with pytest.raises(PlanError) as refusal:
        checked(stretches, [400])
    assert str(refusal.value) == words


def test_every_ring_has_to_be_covered_and_no_other() -> None:
    whole = Stretch(ring=0, from_ft=0, to_ft=400, decision="none")
    with pytest.raises(PlanError, match=r"Hole 1 has no stretches"):
        checked([whole], [400, 100])
    with pytest.raises(PlanError, match="a ring the site does not have"):
        checked([whole, whole.model_copy(update={"ring": 1})], [400])


def test_totals_are_sums_of_the_listed_feet() -> None:
    found = totals(PLAN)
    assert (found.fence_ft, found.undecided_ft, found.none_ft) == (250, 30, 120)
    assert (found.runs, found.undecided_stretches) == (2, 1)


@pytest.mark.parametrize(("feet", "written"), [(0, "0+00"), (7.4, "0+07"), (325.5, "3+26"), (1_099.6, "11+00")])
def test_stations_are_written_the_way_a_survey_does(feet: float, written: str) -> None:
    assert station(feet) == written


def change(what: str, start: float, end: float, before: str, after: str) -> Change:
    return Change.model_validate(
        {"ring": 0, "from_ft": start, "to_ft": end, "what": what, "before": before, "after": after}
    )


def test_a_moved_end_is_reported_as_the_feet_that_changed_answer() -> None:
    moved = cut(400, (50, 150, "fence"), (150, 180, "undecided"), (180, 280, "none"), (280, 450, "fence"))
    assert changes(PLAN, moved, [400]) == [change("decision", 280, 300, "none", "fence")]


def test_a_decision_over_the_first_corner_is_one_change() -> None:
    dropped = cut(400, (50, 150, "fence"), (150, 180, "undecided"), (180, 300, "none"), (300, 450, "none"))
    assert changes(PLAN, dropped, [400]) == [change("decision", 300, 450, "fence", "none")]


def test_a_stronger_fence_is_a_change_of_type_only() -> None:
    backed = [PLAN[0].model_copy(update={"fence_type": "wire"}), *PLAN[1:]]
    assert changes(PLAN, backed, [400]) == [change("type", 50, 150, "standard", "wire")]


def test_splitting_and_joining_are_told_from_deciding() -> None:
    split = cut(
        400, (50, 90, "fence"), (90, 150, "fence"), (150, 180, "undecided"), (180, 300, "none"), (300, 450, "fence")
    )
    assert changes(PLAN, split, [400]) == [change("cut", 90, 90, "fence", "fence")]
    assert changes(split, PLAN, [400]) == [change("join", 90, 90, "fence", "fence")]


def test_nothing_done_is_no_change() -> None:
    assert changes(PLAN, PLAN, [400]) == []


@pytest.mark.parametrize("case", DRAINS, ids=lambda case: case["case"])
def test_what_drains_to_a_run(case: dict[str, Any]) -> None:
    run = Stretch(ring=0, from_ft=case["from_ft"], to_ft=case["to_ft"], decision="fence", fence_type="standard")
    assert drains_to(run, [Drainage(step_ft=case["step_ft"], sqft=case["sqft"])]) == case["drains"]
