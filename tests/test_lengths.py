"""Lengths against a reference that shares no code with PROJ: Vincenty's inverse formula, written out here."""

import math

import numpy as np
import pytest

from silt_fence_estimator.accuracy.tables import projection_rows
from silt_fence_estimator.method.plane import SitePlane, geodesic_m
from silt_fence_estimator.method.stations import RingLine
from silt_fence_estimator.units import feet, whole_feet

A, F = 6_378_137.0, 1 / 298.257223563


def vincenty_m(start: tuple[float, float], end: tuple[float, float]) -> float:
    """T. Vincenty, Survey Review 176 (1975), inverse formula on the WGS84 ellipsoid."""
    b = (1 - F) * A
    u1, u2 = (math.atan((1 - F) * math.tan(math.radians(point[1]))) for point in (start, end))
    difference = lam = math.radians(end[0] - start[0])
    while True:
        sin_s = math.hypot(
            math.cos(u2) * math.sin(lam), math.cos(u1) * math.sin(u2) - math.sin(u1) * math.cos(u2) * math.cos(lam)
        )
        cos_s = math.sin(u1) * math.sin(u2) + math.cos(u1) * math.cos(u2) * math.cos(lam)
        s = math.atan2(sin_s, cos_s)
        sin_a = math.cos(u1) * math.cos(u2) * math.sin(lam) / sin_s
        cos2_a = 1 - sin_a**2
        cos_2m = cos_s - 2 * math.sin(u1) * math.sin(u2) / cos2_a if cos2_a else 0.0
        c = F / 16 * cos2_a * (4 + F * (4 - 3 * cos2_a))
        before = lam
        lam = difference + (1 - c) * F * sin_a * (s + c * sin_s * (cos_2m + c * cos_s * (-1 + 2 * cos_2m**2)))
        if abs(lam - before) < 1e-13:
            break
    u_sq = cos2_a * (A**2 - b**2) / b**2
    big_a = 1 + u_sq / 16384 * (4096 + u_sq * (-768 + u_sq * (320 - 175 * u_sq)))
    big_b = u_sq / 1024 * (256 + u_sq * (-128 + u_sq * (74 - 47 * u_sq)))
    delta = (
        big_b
        * sin_s
        * (
            cos_2m
            + big_b
            / 4
            * (cos_s * (-1 + 2 * cos_2m**2) - big_b / 6 * cos_2m * (-3 + 4 * sin_s**2) * (-3 + 4 * cos_2m**2))
        )
    )
    return b * big_a * (s - delta)


@pytest.mark.parametrize("latitude", [25, 31, 37, 43, 49])
@pytest.mark.parametrize("bearing", [0, 33, 90, 141])
def test_lengths_agree_with_an_independent_formula(latitude: float, bearing: float) -> None:
    """A side of about 1,000 ft at every latitude of the lower 48, to a hundredth of an inch."""
    start = (-84.0, latitude)
    end = (
        -84.0 + 304.8 * math.sin(math.radians(bearing)) / (111_320 * math.cos(math.radians(latitude))),
        latitude + 304.8 * math.cos(math.radians(bearing)) / 111_132,
    )
    assert feet(geodesic_m(start, end)) == pytest.approx(feet(vincenty_m(start, end)), abs=0.001)


@pytest.mark.parametrize("latitude", [25, 37, 49])
def test_a_ring_is_as_long_as_its_sides_and_the_plane_agrees(latitude: float) -> None:
    plane = SitePlane(-84.0, latitude)
    corners = np.array([(-150, -90), (-150, 90), (150, 90), (150, -90)], dtype=float)
    lon, lat = plane.to_lonlat(corners[:, 0], corners[:, 1])
    points = tuple((float(a), float(b)) for a, b in zip(lon, lat, strict=True))
    line = RingLine.of(0, points)
    reference = math.fsum(vincenty_m(a, b) for a, b in zip(points, (*points[1:], points[0]), strict=True))
    assert line.length_m == pytest.approx(reference, abs=0.001)
    assert line.length_m == pytest.approx(960, abs=0.001)


def test_the_site_plane_is_good_to_a_hundredth_of_an_inch_and_utm_is_not() -> None:
    rows = projection_rows()
    assert max(row.plane_ppm for row in rows) < 0.05
    assert max(row.grid_ppm for row in rows) > 100


def test_a_point_along_the_ring_is_as_far_as_asked() -> None:
    points = ((-84.0, 34.0), (-84.0, 34.001), (-83.999, 34.001), (-83.999, 34.0))
    line = RingLine.of(0, points)
    assert geodesic_m(points[0], line.at(50.0)) == pytest.approx(50.0, abs=0.001)
    assert line.at(line.length_m + 5) == pytest.approx(line.at(5))
    round_the_corner = line.between(line.length_m - 10, line.length_m + 10)
    assert round_the_corner[1] == pytest.approx(points[0])
    assert len(round_the_corner) == 3


@pytest.mark.parametrize(("length", "listed"), [(0.0, 0), (10.49, 10), (10.5, 11), (11.5, 12), (1199.999, 1200)])
def test_whole_feet_round_halves_up(length: float, listed: int) -> None:
    assert whole_feet(length) == listed
