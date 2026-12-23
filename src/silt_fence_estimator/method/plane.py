"""The flat plane the maths is done on, and the lengths that are reported.

Positions come in as WGS84 longitude and latitude. Directions and distances to neighboring cells need a flat
plane, so each site gets its own: a transverse Mercator projection centered on the site with a scale of exactly
one there. Lengths that anybody sees are not taken from that plane. They are geodesic, measured on the
ellipsoid between the original corners.
"""

import math
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray
from pyproj import CRS, Geod, Proj

Array = NDArray[np.float64]
LonLat = tuple[float, float]

GEOD = Geod(ellps="WGS84")


class SitePlane:
    """Meters east and north of the middle of one site."""

    def __init__(self, lon: float, lat: float) -> None:
        self.lon = lon
        self.lat = lat
        self._projection = Proj(proj="tmerc", lon_0=lon, lat_0=lat, k=1, x_0=0, y_0=0, ellps="WGS84", units="m")

    @classmethod
    def over(cls, rings: Sequence[Sequence[LonLat]]) -> SitePlane:
        lons = [point[0] for point in rings[0]]
        lats = [point[1] for point in rings[0]]
        return cls((min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2)

    def to_plane(self, lon: Array, lat: Array) -> tuple[Array, Array]:
        x, y = self._projection(lon, lat)
        return np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)

    def to_lonlat(self, x: Array, y: Array) -> tuple[Array, Array]:
        lon, lat = self._projection(x, y, inverse=True)
        return np.asarray(lon, dtype=np.float64), np.asarray(lat, dtype=np.float64)


def geodesic_m(start: LonLat, end: LonLat) -> float:
    """Shortest distance between two points on the WGS84 ellipsoid."""
    return float(GEOD.inv(start[0], start[1], end[0], end[1])[2])


def grid_projection(epsg: int) -> Proj:
    """The projection of an elevation raster, without any shift between datums.

    USGS rasters are on NAD83 and outlines are on WGS84. In the lower 48 the two differ by one to two meters,
    and the published shift between them has an error of the same size, so PROJ applies none by default. Neither
    do we, and docs/method.md says what that means for a run.
    """
    return Proj(CRS.from_epsg(epsg))


def turn_between(before: tuple[float, float], after: tuple[float, float]) -> float:
    """Angle in degrees by which a line turns, 0 when it carries straight on."""
    cross = before[0] * after[1] - before[1] * after[0]
    dot = before[0] * after[0] + before[1] * after[1]
    return abs(math.degrees(math.atan2(cross, dot)))
