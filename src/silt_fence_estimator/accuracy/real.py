"""Fictional site outlines laid over real USGS ground.

The outlines were drawn as plain shapes in meters around a point, before the ground under them was looked at,
and they follow no real property line. The ground is in data/ground, with its source, dates and license in
data/ground/index.json. `tools/fetch_ground.py` fetches it again.

REPORTED sites appear in docs/accuracy.md. TUNING sites were used to choose thresholds and are never reported
as results.
"""

import json
import math
from dataclasses import dataclass, replace
from importlib import resources

import numpy as np
from pyproj import Proj

Point = tuple[float, float]
Ring = tuple[Point, ...]

GROUND = resources.files("silt_fence_estimator.data") / "ground"
CLIP_MARGIN_M = 50.0


@dataclass(frozen=True)
class RealSite:
    key: str
    name: str
    lat: float
    lon: float
    outline_m: tuple[Ring, ...]
    turned_deg: float

    def rings_lonlat(self) -> list[list[Point]]:
        """The outline in degrees, rounded to 7 places (about 1 cm), each ring closed."""
        plane = Proj(proj="tmerc", lat_0=self.lat, lon_0=self.lon, k=1, datum="WGS84", units="m")
        turn = math.radians(self.turned_deg)
        rings = []
        for ring in self.outline_m:
            u = np.array([point[0] for point in ring])
            v = np.array([point[1] for point in ring])
            lon, lat = plane(
                u * math.cos(turn) - v * math.sin(turn), u * math.sin(turn) + v * math.cos(turn), inverse=True
            )
            points = [(round(float(a), 7), round(float(b), 7)) for a, b in zip(lon, lat, strict=True)]
            rings.append([*points, points[0]])
        return rings

    def moved(self, right_m: float, up_m: float) -> RealSite:
        """The same outline laid down a little to one side."""
        rings = tuple(tuple((x + right_m, y + up_m) for x, y in ring) for ring in self.outline_m)
        return replace(self, outline_m=rings)

    def ground_tiff(self) -> bytes:
        return (GROUND / f"{self.key}.tif").read_bytes()


def ground_index() -> dict[str, dict[str, object]]:
    """Source, survey dates and license of every committed clip."""
    index: dict[str, dict[str, object]] = json.loads((GROUND / "index.json").read_text(encoding="utf-8"))
    return index


def _arc(radius: float, from_deg: float, to_deg: float, step_deg: float, center: Point = (0.0, 0.0)) -> Ring:
    """Points along an arc, clockwise from one bearing to another (0 is right, 90 is up)."""
    count = round((from_deg - to_deg) / step_deg)
    angles = [math.radians(from_deg - i * step_deg) for i in range(count + 1)]
    return tuple((center[0] + radius * math.cos(a), center[1] + radius * math.sin(a)) for a in angles)


REPORTED: tuple[RealSite, ...] = (
    RealSite(
        "ga-oconee",
        "River bluff, Greene County, Georgia",
        33.7200,
        -83.2800,
        (((-95, 60), (-20, 85), (70, 70), (105, 10), (60, -70), (-30, -80), (-100, -25)),),
        0,
    ),
    RealSite(
        "sc-wateree",
        "Upper Coastal Plain, Sumter County, South Carolina",
        33.7900,
        -80.5200,
        (((-120, 75), (80, 75), (120, 40), (120, -75), (-120, -75)),),
        22,
    ),
    RealSite(
        "ga-satilla",
        "Flatwoods, Ware County, Georgia",
        31.1200,
        -82.2800,
        (((-110, 90), (110, 90), (110, -90), (-110, -90)),),
        -8,
    ),
    RealSite(
        "nc-south-mountains",
        "Mountain slope, Burke County, North Carolina",
        35.6000,
        -81.6600,
        (((-85, 30), (-30, 75), (50, 65), (90, 5), (40, -70), (-60, -60)),),
        0,
    ),
    RealSite(
        "tn-plateau",
        "Cumberland Plateau, Marion County, Tennessee",
        35.1400,
        -85.4300,
        (((-115, 95), (0, 95), (0, 10), (115, 10), (115, -95), (-115, -95)),),
        35,
    ),
    RealSite(
        "sc-sandhills",
        "Sandhills, Chesterfield County, South Carolina",
        34.5700,
        -80.0900,
        ((*_arc(95, 160, 20, 5, (0, -20)), (110, -80), (-110, -80)),),
        0,
    ),
    RealSite(
        "al-talladega",
        "Road corridor, Clay County, Alabama",
        33.4500,
        -85.8000,
        (((-210, 12), (210, 12), (210, -12), (-210, -12)),),
        -48,
    ),
    RealSite(
        "fl-blackwater",
        "Pine uplands, Santa Rosa County, Florida",
        30.8700,
        -86.8600,
        (
            ((-100, 85), (95, 85), (110, -20), (60, -85), (-100, -85)),
            ((-30, 20), (25, 20), (25, -25), (-30, -25)),
        ),
        12,
    ),
    RealSite(
        "ga-reservoir",
        "Reservoir shore, Lincoln County, Georgia",
        33.8550,
        -82.4000,
        (((-105, 40), (0, 80), (105, 35), (80, -75), (-90, -70)),),
        -15,
    ),
    RealSite(
        "ga-interstate",
        "Interstate frontage, Greene County, Georgia",
        33.5560,
        -83.1900,
        (((-130, 65), (110, 65), (130, -65), (-130, -65)),),
        63,
    ),
)

TUNING: tuple[RealSite, ...] = (
    RealSite(
        "tune-ga-foothills",
        "Blue Ridge foothills, Gilmer County, Georgia",
        34.7400,
        -84.1500,
        (((-90, 0), (-45, 70), (45, 80), (95, 10), (50, -65), (-50, -75)),),
        0,
    ),
    RealSite(
        "tune-sc-francis-marion",
        "Lower Coastal Plain, Berkeley County, South Carolina",
        33.1700,
        -79.7200,
        (((-100, 70), (100, 70), (100, -70), (-100, -70)),),
        31,
    ),
    RealSite(
        "tune-sc-sumter",
        "Piedmont forest, Newberry County, South Carolina",
        34.5400,
        -81.6000,
        (((-100, -80), (-100, 80), (-10, 80), (-10, 0), (100, 0), (100, -80)),),
        -20,
    ),
    RealSite(
        "tune-tn-natchez",
        "Dissected uplands, Henderson County, Tennessee",
        35.7900,
        -88.2600,
        (
            ((-110, 50), (10, 90), (110, 20), (70, -85), (-80, -70)),
            ((-40, 25), (10, 35), (20, -15), (-35, -20)),
        ),
        0,
    ),
    RealSite(
        "tune-al-conecuh",
        "Coastal Plain corridor, Escambia County, Alabama",
        31.0800,
        -86.6700,
        (((-190, 10), (190, 10), (190, -10), (-190, -10)),),
        25,
    ),
    RealSite(
        "tune-ga-piedmont",
        "Piedmont, Jones County, Georgia",
        33.1000,
        -83.7200,
        ((*_arc(85, 200, -20, 5), (75, -80), (-70, -85)),),
        10,
    ),
)
