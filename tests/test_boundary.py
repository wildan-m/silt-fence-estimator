"""What is accepted as a site outline, what is refused, and whether the refusal helps."""

import json
import math

import pytest

from silt_fence_estimator.method.boundary import BoundaryError, check, from_geojson, read_boundary
from silt_fence_estimator.method.plane import LonLat, geodesic_m
from silt_fence_estimator.method.stations import RingLine

LON, LAT = -83.2, 33.7
EAST = 1 / (111_320 * math.cos(math.radians(LAT)))  # degrees for one meter, near enough for drawing
NORTH = 1 / 110_950


def at(x: float, y: float) -> LonLat:
    return LON + x * EAST, LAT + y * NORTH


def ring(*corners: tuple[float, float]) -> list[LonLat]:
    points = [at(*corner) for corner in corners]
    return [*points, points[0]]


SQUARE = ring((0, 0), (100, 0), (100, 100), (0, 100))


def geojson(*rings: list[LonLat]) -> bytes:
    return json.dumps({"type": "Polygon", "coordinates": rings}).encode()


def refusal(content: bytes) -> BoundaryError:
    with pytest.raises(BoundaryError) as caught:
        read_boundary(content)
    return caught.value


def test_a_polygon_a_feature_and_a_collection_all_read_the_same() -> None:
    polygon = {"type": "Polygon", "coordinates": [SQUARE]}
    feature = {"type": "Feature", "properties": {}, "geometry": polygon}
    collection = {"type": "FeatureCollection", "features": [feature]}
    assert from_geojson(polygon) == from_geojson(feature) == from_geojson(collection)
    assert from_geojson(polygon).area_m2 == pytest.approx(10_000, rel=0.01)


def test_a_kml_with_a_hole() -> None:
    hole = ring((30, 30), (50, 30), (50, 50), (30, 50))

    def coordinates(points: list[LonLat]) -> str:
        return " ".join(f"{lon},{lat},0" for lon, lat in points)

    kml = (
        '<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><Polygon>'
        f"<outerBoundaryIs><LinearRing><coordinates>{coordinates(SQUARE)}</coordinates></LinearRing></outerBoundaryIs>"
        f"<innerBoundaryIs><LinearRing><coordinates>{coordinates(hole)}</coordinates></LinearRing></innerBoundaryIs>"
        "</Polygon></Placemark></Document></kml>"
    )
    boundary = read_boundary(kml.encode())
    assert len(boundary.rings) == 2
    assert boundary == read_boundary(geojson(SQUARE, hole))
    assert boundary.area_m2 == pytest.approx(9_600, rel=0.01)


def test_rings_run_clockwise_however_they_were_drawn() -> None:
    assert set(check([SQUARE]).rings[0]) == set(check([SQUARE[::-1]]).rings[0])
    line = RingLine.of(0, check([SQUARE]).rings[0])
    first, second = line.at(0), line.at(100)
    assert first == pytest.approx(at(0, 0))
    assert second[1] > first[1]  # clockwise from the lower left corner goes up


@pytest.mark.parametrize(
    ("content", "code", "words"),
    [
        (b"", "empty", "empty"),
        (b"hello", "unknown_format", "neither GeoJSON nor KML"),
        (b"PK\x03\x04 and so on", "zipped", "Unzip"),
        (b'{"type": "Polygon", "coordinates": [[', "not_json", "breaks off"),
        (b"[" * 200_000, "not_json", ""),
        (b"<kml><Placemark>", "not_kml", "cannot be read"),
        (b'<!DOCTYPE a [<!ENTITY b "c">]><kml>&b;</kml>', "unsafe_xml", "never needs"),
        (b"{}", "no_outline", "no polygon"),
        (b'{"type": "Point", "coordinates": [1, 2]}', "no_outline", "no polygon"),
        (b'{"type": "Polygon", "coordinates": [[["a", "b"]]]}', "bad_coordinates", "not a pair"),
        (b'{"type": "Polygon", "coordinates": [[[1e999, 2], [3, 4], [5, 6]]]}', "bad_coordinates", "not a pair"),
        (geojson(ring((0, 0), (10, 0))), "too_few_corners", "at least three"),
        (geojson(ring((0, 0), (12, 0), (12, 12), (0, 12))), "tiny", "2,500 sq ft"),
        (geojson(ring((0, 0), (1300, 0), (1300, 100), (0, 100))), "huge", "The largest site is 4,000 ft across"),
        (geojson(ring((0, 0), (30_000, 0), (30_000, 100), (0, 100))), "huge", "miles"),
        (geojson(SQUARE[:-1]), "open", "stops 328 ft short"),
        (geojson([(lat, lon) for lon, lat in SQUARE]), "swapped", "wrong way round"),
        (
            geojson([(500_000.0, 3_700_000.0), (500_100.0, 3_700_000.0), (500_100.0, 3_700_100.0)]),
            "not_degrees",
            "WGS 84",
        ),
        (geojson([(lon - 72, lat + 20) for lon, lat in SQUARE]), "outside", "lower 48"),
        (geojson(SQUARE, ring((200, 0), (250, 0), (250, 50), (200, 50))), "hole_outside", "Hole 1 lies outside"),
        (geojson(SQUARE, ring((50, 50), (150, 50), (150, 80), (50, 80))), "hole_crosses", "Hole 1 crosses the outline"),
        (geojson(SQUARE, ring((50, 50), (53, 50), (53, 53), (50, 53))), "tiny_hole", "Remove it"),
        (
            geojson(SQUARE, ring((20, 20), (70, 20), (70, 70), (20, 70)), ring((30, 30), (50, 30), (50, 50), (30, 50))),
            "hole_overlap",
            "Hole 2 overlaps hole 1",
        ),
        (b" " * 2_000_001, "too_big_file", "2 MB"),
    ],
    ids=lambda value: value if isinstance(value, str) and " " not in value and len(value) > 3 else "",
)
def test_refusals_say_what_is_wrong(content: bytes, code: str, words: str) -> None:
    fault = refusal(content)
    assert fault.code == code
    assert words in fault.message
    assert fault.message.isascii()


def test_a_crossing_outline_is_told_where_it_crosses() -> None:
    bow_tie = ring((0, 0), (100, 100), (100, 0), (0, 100))
    fault = refusal(geojson(bow_tie))
    assert fault.code == "crossing"
    assert "side 1 (corner 1 to corner 2) meets side 3 (corner 3 to corner 4)" in fault.message
    assert fault.at is not None
    assert geodesic_m(fault.at, at(50, 50)) < 0.5


def test_a_spike_that_doubles_back_is_refused() -> None:
    fault = refusal(geojson(ring((0, 0), (100, 0), (100, 100), (50, 100), (50, 160), (50, 100.0), (0, 100))))
    assert fault.code == "crossing"


def test_a_corner_on_another_side_is_refused() -> None:
    fault = refusal(geojson(ring((0, 0), (100, 0), (100, 100), (50, 0), (0, 100))))
    assert fault.code == "crossing"


def test_several_outlines_are_refused_with_their_number() -> None:
    data = {"type": "MultiPolygon", "coordinates": [[SQUARE], [ring((200, 0), (300, 0), (300, 90), (200, 90))]]}
    assert "2 outlines" in refusal(json.dumps(data).encode()).message


def test_a_ring_that_closes_within_half_a_meter_is_closed_for_you() -> None:
    nearly = [*SQUARE[:-1], at(0.2, 0.1)]
    assert len(check([nearly]).rings[0]) == 4


def test_five_thousand_corners_are_checked_quickly_enough() -> None:
    round_site = ring(
        *[(200 * math.cos(math.tau * i / 5000), 200 * math.sin(math.tau * i / 5000)) for i in range(4999)]
    )
    assert len(check([round_site]).rings[0]) == 4999
