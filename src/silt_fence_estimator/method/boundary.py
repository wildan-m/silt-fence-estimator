"""Reading a site outline and refusing one that cannot be measured.

An outline is accepted only when every later step can rely on it: closed, not crossing itself, of a size the
ground data can settle, in degrees, inside the area covered. A refusal always says what is wrong and where, in
words that help the person fix the drawing.
"""

import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from silt_fence_estimator.method.plane import LonLat, SitePlane, geodesic_m
from silt_fence_estimator.units import SQUARE_METERS_PER_ACRE, feet

SMALLEST_SITE_SQFT = 2_500
SMALLEST_HOLE_SQFT = 400
LARGEST_SPAN_FT = 4_000
MOST_POINTS = 5_000
LARGEST_FILE_BYTES = 2_000_000
CLOSED_WITHIN_M = 0.5
SAME_POINT_M = 0.01
COVERAGE = (-125.0, 24.3, -66.5, 49.5)  # the lower 48 states: west, south, east, north


class BoundaryError(ValueError):
    """The outline cannot be measured. `at` is where to look, as longitude and latitude, when there is a place."""

    def __init__(self, code: str, message: str, at: LonLat | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.at = at


@dataclass(frozen=True)
class Boundary:
    """A checked outline. The first ring is the site, the others are holes left out of it.

    Rings are open (the first corner is not repeated) and run clockwise seen from above, holes included, so a
    distance along a ring always means the same thing: clockwise from its first corner.
    """

    rings: tuple[tuple[LonLat, ...], ...]
    area_m2: float

    @property
    def acres(self) -> float:
        return self.area_m2 / SQUARE_METERS_PER_ACRE

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        lons = [point[0] for point in self.rings[0]]
        lats = [point[1] for point in self.rings[0]]
        return min(lons), min(lats), max(lons), max(lats)

    def geojson(self) -> dict[str, Any]:
        """A GeoJSON polygon with the ring directions the standard asks for: outside counterclockwise."""
        rings = []
        for number, ring in enumerate(self.rings):
            points = [list(point) for point in ring]
            if number == 0:
                points = [points[0], *reversed(points[1:])]
            rings.append([*points, points[0]])
        return {"type": "Polygon", "coordinates": rings}


def place(point: LonLat) -> str:
    return f"{point[1]:.5f}, {point[0]:.5f}"


# ---------------------------------------------------------------- reading files


def read_boundary(content: bytes) -> Boundary:
    """Read a GeoJSON or KML file, whichever it turns out to be."""
    if len(content) > LARGEST_FILE_BYTES:
        raise BoundaryError("too_big_file", "The file is over 2 MB. A site outline is a few kilobytes at most.")
    if content[:2] == b"PK":
        raise BoundaryError(
            "zipped",
            "This is a zipped file (KMZ or a zipped shapefile). Unzip it and upload the KML or GeoJSON inside.",
        )
    text = content.lstrip(b"\xef\xbb\xbf \t\r\n")
    if not text:
        raise BoundaryError("empty", "The file is empty.")
    if text[:1] == b"<":
        return from_kml(content)
    if text[:1] in (b"{", b"["):
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, UnicodeDecodeError) as fault:
            where = f" at line {fault.lineno}" if isinstance(fault, json.JSONDecodeError) else ""
            raise BoundaryError("not_json", f"The file starts like GeoJSON but breaks off{where}.") from fault
        except RecursionError as fault:
            raise BoundaryError("not_json", "The file is nested far deeper than any site outline.") from fault
        return from_geojson(data)
    raise BoundaryError("unknown_format", "This is neither GeoJSON nor KML. Export the outline in one of the two.")


def from_geojson(data: Any) -> Boundary:
    """Accepts a polygon, a feature holding one, or a collection holding exactly one."""
    outlines: list[Any] = []
    lines: list[Any] = []
    _collect_geojson(data, outlines, lines, depth=0)
    if not outlines and len(lines) == 1:
        outlines = [[lines[0]]]  # a closed line is an outline; an open one is refused below, with the gap
    if not outlines:
        raise BoundaryError("no_outline", "There is no outline in the file: it holds no polygon.")
    if len(outlines) > 1:
        raise BoundaryError("several_outlines", f"The file holds {len(outlines)} outlines. Upload one site at a time.")
    try:
        rings = [[(float(point[0]), float(point[1])) for point in ring] for ring in outlines[0]]
    except (TypeError, ValueError, IndexError, KeyError) as fault:
        raise BoundaryError("bad_coordinates", "The outline has a point that is not a pair of numbers.") from fault
    return check(rings)


def _collect_geojson(data: Any, outlines: list[Any], lines: list[Any], depth: int) -> None:
    if not isinstance(data, dict) or depth > 8:
        return
    kind, coordinates = data.get("type"), data.get("coordinates")
    if kind == "Polygon" and isinstance(coordinates, list):
        outlines.append(coordinates)
    elif kind == "MultiPolygon" and isinstance(coordinates, list):
        outlines.extend(coordinates)
    elif kind == "LineString" and isinstance(coordinates, list):
        lines.append(coordinates)
    elif kind == "Feature":
        _collect_geojson(data.get("geometry"), outlines, lines, depth + 1)
    elif kind in ("FeatureCollection", "GeometryCollection"):
        for item in data.get("features") or data.get("geometries") or []:
            _collect_geojson(item, outlines, lines, depth + 1)


def from_kml(content: bytes) -> Boundary:
    try:
        root = ElementTree.fromstring(content, forbid_dtd=True)
    except DefusedXmlException as fault:
        raise BoundaryError("unsafe_xml", "The KML holds definitions a site outline never needs.") from fault
    except ElementTree.ParseError as fault:
        raise BoundaryError("not_kml", f"The KML cannot be read: {fault}.") from fault
    polygons = [node for node in root.iter() if _local(node.tag) == "Polygon"]
    if len(polygons) > 1:
        raise BoundaryError("several_outlines", f"The file holds {len(polygons)} outlines. Upload one site at a time.")
    if polygons:
        outer = [node for node in polygons[0].iter() if _local(node.tag) == "outerBoundaryIs"]
        inner = [node for node in polygons[0].iter() if _local(node.tag) == "innerBoundaryIs"]
        rings = [ring for part in (*outer, *inner) for ring in _kml_rings(part)]
    else:
        rings = [ring for node in root.iter() if _local(node.tag) == "LineString" for ring in _kml_rings(node)]
        if len(rings) > 1:
            raise BoundaryError("several_outlines", f"The file holds {len(rings)} lines and no polygon.")
    if not rings:
        raise BoundaryError("no_outline", "There is no outline in the file: it holds no polygon.")
    return check(rings)


def _local(tag: object) -> str:
    return str(tag).rsplit("}", 1)[-1]


def _kml_rings(node: Any) -> list[list[LonLat]]:
    rings = []
    for part in node.iter():
        if _local(part.tag) != "coordinates":
            continue
        ring = []
        for entry in (part.text or "").split():
            fields = entry.split(",")
            try:
                ring.append((float(fields[0]), float(fields[1])))
            except (ValueError, IndexError) as fault:
                raise BoundaryError(
                    "bad_coordinates", f'The outline has a point that is not a pair of numbers: "{entry[:40]}".'
                ) from fault
        rings.append(ring)
    return rings


# ---------------------------------------------------------------- checks


def check(rings: Sequence[Sequence[LonLat]]) -> Boundary:
    """Every rule an outline has to pass, in the order that gives the most useful first message."""
    if not rings or not rings[0]:
        raise BoundaryError("no_outline", "There is no outline: it holds no points.")
    points = [point for ring in rings for point in ring]
    if len(points) > MOST_POINTS:
        raise BoundaryError(
            "too_many_points", f"The outline has {len(points):,} points. Simplify it to {MOST_POINTS:,} or fewer."
        )
    _check_degrees(points)
    closed = [_close(ring, number) for number, ring in enumerate(rings)]
    _check_span(closed[0])

    plane = SitePlane.over(closed)
    flat = [_flatten(plane, ring) for ring in closed]
    for number, ring in enumerate(flat):
        _check_crossing(ring, closed[number], number)
    for number in range(1, len(flat)):
        _check_hole(flat, closed, number)

    areas = [abs(_signed_area(ring)) for ring in flat]
    area_sqft = areas[0] / 0.3048**2
    if area_sqft < SMALLEST_SITE_SQFT:
        raise BoundaryError(
            "tiny",
            f"The outline holds {area_sqft:,.0f} sq ft. The ground data has one height per square meter, so the "
            f"smallest site it can settle is {SMALLEST_SITE_SQFT:,} sq ft.",
            closed[0][0],
        )
    clockwise = tuple(
        tuple(ring) if _signed_area(plan) < 0 else (ring[0], *reversed(ring[1:]))
        for ring, plan in zip(closed, flat, strict=True)
    )
    return Boundary(rings=clockwise, area_m2=areas[0] - math.fsum(areas[1:]))


def ring_name(number: int) -> str:
    return "The outline" if number == 0 else f"Hole {number}"


def _check_degrees(points: Iterable[LonLat]) -> None:
    listed = list(points)
    if not all(math.isfinite(value) for point in listed for value in point):
        raise BoundaryError("bad_coordinates", "The outline has a point that is not a pair of numbers.")
    first = listed[0]
    if any(abs(lon) > 180 or abs(lat) > 180 for lon, lat in listed):
        raise BoundaryError(
            "not_degrees",
            f"The first point is {first[0]:,.1f}, {first[1]:,.1f}, which is not longitude and latitude. Save the "
            "outline in WGS 84 degrees and upload it again.",
        )
    west, south, east, north = COVERAGE
    if all(west <= lon <= east and south <= lat <= north for lon, lat in listed):
        return
    if all(west <= lat <= east and south <= lon <= north for lon, lat in listed):
        raise BoundaryError(
            "swapped",
            f"Longitude and latitude are the wrong way round: the first point reads {first[0]:.4f}, {first[1]:.4f}. "
            "Longitude comes first, and is negative in the United States.",
        )
    outside = next(p for p in listed if not (west <= p[0] <= east and south <= p[1] <= north))
    raise BoundaryError(
        "outside",
        f"The outline reaches {place(outside)}, outside the lower 48 states, where the ground data is.",
        outside,
    )


def _close(ring: Sequence[LonLat], number: int) -> list[LonLat]:
    """Drop the repeated last point and points on top of each other. Refuse a ring that does not come back."""
    points = [ring[0]]
    for point in ring[1:]:
        if geodesic_m(points[-1], point) > SAME_POINT_M:
            points.append(point)
    if len(points) >= 3:
        gap = geodesic_m(points[0], points[-1])
        if gap > CLOSED_WITHIN_M:
            raise BoundaryError(
                "open",
                f"{ring_name(number)} is open: it stops {feet(gap):,.0f} ft short of where it starts, near "
                f"{place(points[-1])}. Close it and upload it again.",
                points[-1],
            )
        points.pop()
    if len(points) < 3:
        raise BoundaryError(
            "too_few_corners",
            f"{ring_name(number)} has {len(points)} corner{'s' if len(points) != 1 else ''}. It needs at least three.",
            points[0],
        )
    return points


def _check_span(ring: Sequence[LonLat]) -> None:
    lons, lats = [point[0] for point in ring], [point[1] for point in ring]
    middle = (min(lats) + max(lats)) / 2
    wide = geodesic_m((min(lons), middle), (max(lons), middle))
    tall = geodesic_m((lons[0], min(lats)), (lons[0], max(lats)))
    span = feet(max(wide, tall))
    if span > LARGEST_SPAN_FT:
        distance = f"{span / 5_280:,.1f} miles" if span > 5_280 else f"{span:,.0f} ft"
        raise BoundaryError(
            "huge",
            f"The outline is {distance} across. The largest site is {LARGEST_SPAN_FT:,} ft across: split it and "
            "measure each part.",
            ring[0],
        )


Plan = np.ndarray  # corners in meters, one row each


def _flatten(plane: SitePlane, ring: Sequence[LonLat]) -> Plan:
    x, y = plane.to_plane(np.array([p[0] for p in ring]), np.array([p[1] for p in ring]))
    return np.column_stack([x, y])


def _signed_area(ring: Plan) -> float:
    x, y = ring[:, 0], ring[:, 1]
    return float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y) / 2)


def _side(number: int, count: int) -> str:
    return f"side {number + 1} (corner {number + 1} to corner {(number + 1) % count + 1})"


def _check_crossing(plan: Plan, ring: Sequence[LonLat], number: int) -> None:
    """Find two sides that touch without being neighbors, or neighbors that fold back over each other."""
    count = len(plan)
    ends = np.roll(plan, -1, axis=0)
    for i in range(count):
        following = (i + 1) % count
        one, two = ends[i] - plan[i], ends[following] - plan[following]
        cross = one[0] * two[1] - one[1] * two[0]
        if abs(cross) < 1e-9 * max(1.0, float(np.hypot(*one) * np.hypot(*two))) and float(one @ two) < 0:
            raise BoundaryError(
                "crossing",
                f"{ring_name(number)} doubles back on itself at corner {following + 1}, near {place(ring[following])}.",
                ring[following],
            )
        others = np.arange(i + 2, count - 1 if i == 0 else count)  # the last side ends where the first begins
        if not len(others):
            continue
        hit, share = _meets(plan[i], ends[i], plan[others], ends[others])
        if hit.any():
            j = int(others[np.flatnonzero(hit)[0]])
            along = float(share[np.flatnonzero(hit)[0]])
            start, end = ring[i], ring[(i + 1) % count]
            at = (start[0] + along * (end[0] - start[0]), start[1] + along * (end[1] - start[1]))
            raise BoundaryError(
                "crossing",
                f"{ring_name(number)} crosses itself near {place(at)}: {_side(i, count)} meets {_side(j, count)}. "
                "Move one of those corners.",
                at,
            )


def _meets(a: Plan, b: Plan, starts: Plan, ends: Plan) -> tuple[np.ndarray, np.ndarray]:
    """Which of many segments touch the segment a-b, and how far along a-b."""
    along, others, offset = b - a, ends - starts, starts - a
    cross = along[0] * others[:, 1] - along[1] * others[:, 0]
    safe = np.where(np.abs(cross) < 1e-12, np.nan, cross)
    share = (offset[:, 0] * others[:, 1] - offset[:, 1] * others[:, 0]) / safe
    other_share = (offset[:, 0] * along[1] - offset[:, 1] * along[0]) / safe
    edge = 1e-9
    hit = (share >= -edge) & (share <= 1 + edge) & (other_share >= -edge) & (other_share <= 1 + edge)
    return hit, np.clip(np.nan_to_num(share), 0, 1)


def _check_hole(flat: list[Plan], closed: list[list[LonLat]], number: int) -> None:
    area_sqft = abs(_signed_area(flat[number])) / 0.3048**2
    if area_sqft < SMALLEST_HOLE_SQFT:
        raise BoundaryError(
            "tiny_hole",
            f"Hole {number} holds {area_sqft:,.0f} sq ft, less than the ground data can see. Remove it, or draw it "
            f"at {SMALLEST_HOLE_SQFT} sq ft or more.",
            closed[number][0],
        )
    for other in range(number):
        ring, ends = flat[other], np.roll(flat[other], -1, axis=0)
        for i, corner in enumerate(flat[number]):
            hit, share = _meets(corner, flat[number][(i + 1) % len(flat[number])], ring, ends)
            if hit.any():
                start, end = closed[number][i], closed[number][(i + 1) % len(closed[number])]
                along = float(share[np.flatnonzero(hit)[0]])
                at = (start[0] + along * (end[0] - start[0]), start[1] + along * (end[1] - start[1]))
                raise BoundaryError(
                    "hole_crosses", f"Hole {number} crosses {ring_name(other).lower()} near {place(at)}.", at
                )
        inside = _holds(ring, flat[number][0])
        if other == 0 and not inside:
            raise BoundaryError(
                "hole_outside",
                f"Hole {number} lies outside the outline, near {place(closed[number][0])}.",
                closed[number][0],
            )
        if other > 0 and (inside or _holds(flat[number], ring[0])):
            raise BoundaryError(
                "hole_overlap",
                f"Hole {number} overlaps hole {other}, near {place(closed[number][0])}.",
                closed[number][0],
            )


def _holds(ring: Plan, point: Plan) -> bool:
    """Whether a ring contains a point, by counting how often a ray to the right crosses it."""
    x, y = float(point[0]), float(point[1])
    ends = np.roll(ring, -1, axis=0)
    spans = (ring[:, 1] > y) != (ends[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        at = ring[:, 0] + (y - ring[:, 1]) / (ends[:, 1] - ring[:, 1]) * (ends[:, 0] - ring[:, 0])
    return bool(np.count_nonzero(spans & (x < at)) % 2)
