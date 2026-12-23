"""Prices, the rounding rule and the minimum. Every expected figure is worked out from the rule with fractions."""

from fractions import Fraction

import pytest
from pydantic import ValidationError

from silt_fence_estimator.desk.plan import FenceType, Stretch
from silt_fence_estimator.desk.pricing import FIRST_BOOK, Extras, PriceBook, PriceError, dollars, price

BOOK = FIRST_BOOK.model_copy(update={"minimum_job": 0, "mobilization": 0})


def run(feet: float, fence_type: FenceType = "standard", start: float = 0.0) -> Stretch:
    return Stretch(ring=0, from_ft=start, to_ft=start + feet, decision="fence", fence_type=fence_type)


@pytest.mark.parametrize(("feet", "listed"), [(100.0, 100), (100.4, 100), (100.5, 101), (101.5, 102), (0.5, 1)])
def test_each_run_is_priced_at_whole_feet_halves_up(feet: float, listed: int) -> None:
    priced = price([run(feet)], Extras(), BOOK)
    assert priced.fence_ft == listed
    assert priced.total_cents == listed * BOOK.standard_per_ft


def test_the_feet_on_the_quote_are_the_sum_of_the_feet_in_the_list() -> None:
    runs = [run(10.4), run(10.4), run(10.4)]
    assert price(runs, Extras(), BOOK).fence_ft == 30  # and not 31, which is what 31.2 ft would round to


def test_every_fence_type_has_its_own_line_and_price() -> None:
    priced = price([run(100), run(200, "wire"), run(300, "super"), run(50, "wire")], Extras(), BOOK)
    assert [(line.label, line.quantity, line.each_cents) for line in priced.lines] == [
        ("Silt fence", 100, BOOK.standard_per_ft),
        ("Wire-backed silt fence", 250, BOOK.wire_per_ft),
        ("Super silt fence (chain link)", 300, BOOK.super_per_ft),
    ]
    assert priced.total_cents == sum(line.total_cents for line in priced.lines)


def test_only_fence_is_priced() -> None:
    none = Stretch(ring=0, from_ft=0, to_ft=400, decision="none")
    undecided = Stretch(ring=0, from_ft=400, to_ft=500, decision="undecided")
    assert price([none, undecided], Extras(), BOOK).total_cents == 0


@pytest.mark.parametrize("hard_ft", [1, 3, 7, 77, 150])
@pytest.mark.parametrize("percent", [1, 25, 33])
def test_hard_ground_is_rounded_once_to_the_nearest_cent_halves_up(hard_ft: int, percent: int) -> None:
    book = BOOK.model_copy(update={"hard_ground_percent": percent})
    runs = [run(101), run(49, "wire")]
    fence = Fraction(101 * book.standard_per_ft + 49 * book.wire_per_ft)
    exact = fence * Fraction(hard_ft, 150) * Fraction(percent, 100)
    extra = next(line for line in price(runs, Extras(hard_ground_ft=hard_ft), book).lines if line.kind == "hard_ground")
    assert extra.total_cents == (exact + Fraction(1, 2)).__floor__()


def test_more_hard_ground_than_fence_is_refused() -> None:
    with pytest.raises(PriceError, match="Hard ground is 101 ft, but there are only 100 ft of fence"):
        price([run(100)], Extras(hard_ground_ft=101), BOOK)


def test_outlets_gates_and_mobilization() -> None:
    book = BOOK.model_copy(update={"mobilization": 32_500})
    priced = price([run(100)], Extras(outlets=2, gates=1), book)
    assert priced.total_cents == 100 * book.standard_per_ft + 2 * book.outlet_each + book.gate_each + 32_500


def test_a_small_job_is_brought_up_to_the_minimum_on_a_line_of_its_own() -> None:
    book = BOOK.model_copy(update={"minimum_job": 120_000})
    priced = price([run(100)], Extras(), book)
    assert priced.lines[-1].kind == "minimum"
    assert priced.lines[-1].total_cents == 120_000 - 100 * book.standard_per_ft
    assert priced.total_cents == 120_000 == sum(line.total_cents for line in priced.lines)


def test_a_job_right_at_the_minimum_gets_no_extra_line() -> None:
    book = BOOK.model_copy(update={"minimum_job": 100 * BOOK.standard_per_ft})
    assert [line.kind for line in price([run(100)], Extras(), book).lines] == ["fence"]


@pytest.mark.parametrize(("cents", "written"), [(0, "$0.00"), (5, "$0.05"), (123_456_789, "$1,234,567.89")])
def test_dollars_are_written_from_whole_cents(cents: int, written: str) -> None:
    assert dollars(cents) == written


@pytest.mark.parametrize("wrong", [3.65, -1, "365", True, 10_000_001])
def test_a_price_is_whole_cents_or_nothing(wrong: object) -> None:
    with pytest.raises(ValidationError):
        PriceBook.model_validate({**FIRST_BOOK.model_dump(), "standard_per_ft": wrong})


def test_the_first_edition_carries_the_published_drainage_rule() -> None:
    """A quarter acre to 100 ft without backing, one acre to 150 ft with it."""
    assert FIRST_BOOK.most_sqft("standard", 100) == 43_560 / 4
    assert FIRST_BOOK.most_sqft("wire", 150) == FIRST_BOOK.most_sqft("super", 150) == 43_560
