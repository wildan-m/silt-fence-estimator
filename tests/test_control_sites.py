"""The right answers of the control sites, checked a second way.

control.py works the answers out with formulas. accuracy/walk.py walks each outline in one-centimeter steps and
applies the definition directly to the formula of the ground. The measuring code is not involved in either.
"""

import math

import pytest

from silt_fence_estimator.accuracy.control import RUNS_ALONG_BELOW_DEG, reported_control_sites
from silt_fence_estimator.accuracy.walk import walk

FLAT_BELOW = 0.006
SITES = {site.key: site for site in reported_control_sites()}


@pytest.mark.parametrize("key", SITES)
def test_the_formula_agrees_with_a_walk_along_the_outline(key: str) -> None:
    site = SITES[key]
    rings = walk(site.rings, site.ground, RUNS_ALONG_BELOW_DEG, FLAT_BELOW)
    assert math.fsum((w.step_m * w.leaves).sum() for w in rings) == pytest.approx(site.leaves_m, abs=0.03)
    assert math.fsum((w.step_m * w.flat).sum() for w in rings) == pytest.approx(site.flat_m, abs=0.03)
    for stretches, answer in ((site.leaves, "leaves"), (site.flat, "flat")):
        for stretch in stretches:
            ring = rings[stretch.ring]
            within = (ring.at_m > stretch.from_m + 0.02) & (ring.at_m < stretch.to_m - 0.02)
            assert within.any()
            assert getattr(ring, answer)[within].all(), f"{key}: {stretch} does not hold along its whole length"


def test_the_sites_cover_the_shapes_the_method_has_to_handle() -> None:
    assert len(SITES) == 12
    assert {"ridge", "valley", "saddle", "l-shape", "curved", "hole", "strip"} <= set(SITES)


@pytest.mark.parametrize("key", SITES)
def test_the_written_formula_ends_with_the_length_the_site_claims(key: str) -> None:
    site = SITES[key]
    if key != "saddle":  # its two runs are given by the formula of their ends
        assert f"{site.leaves_m:.0f} m" in site.formula or f"{site.leaves_m:.1f} m" in site.formula
