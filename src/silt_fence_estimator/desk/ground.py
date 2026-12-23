"""Where the desk gets its ground: from the clips that ship with it, or else from USGS."""

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from silt_fence_estimator.accuracy.real import GROUND
from silt_fence_estimator.method.boundary import Boundary
from silt_fence_estimator.method.plane import Array, SitePlane, grid_projection
from silt_fence_estimator.sources import ElevationClip, SourceError, Survey, UsgsElevation
from silt_fence_estimator.sources.usgs import box_of, utm_zone_epsg, whole_meter_box

MARGIN_M = 50.0
LEAST_MARGIN_M = 30.0  # the widest reading reaches 14 m, and hills beyond it decide what drains where


@dataclass(frozen=True)
class _Shipped:
    key: str
    epsg: int
    box: tuple[float, float, float, float]
    notes: dict[str, object]


class GroundLibrary:
    """Asks for one piece of ground at a time, so that the public service never sees two requests at once."""

    def __init__(self, usgs: UsgsElevation | None) -> None:
        self._usgs = usgs
        self._one_at_a_time = threading.Lock()

    @cached_property
    def _shipped(self) -> list[_Shipped]:
        index = json.loads((GROUND / "index.json").read_text(encoding="utf-8"))
        return [_Shipped(key, *box_of((GROUND / f"{key}.tif").read_bytes()), notes) for key, notes in index.items()]

    def around(self, lon: float, lat: float, span_m: float, asking: Callable[[], None]) -> ElevationClip:
        """A square of ground to draw an outline on. `asking` is called when USGS has to be asked."""
        epsg = utm_zone_epsg(lon)
        east, north = grid_projection(epsg)(lon, lat)
        for clip in self._shipped:
            west_edge, south_edge, east_edge, north_edge = clip.box
            room = min(east - west_edge, east_edge - east, north - south_edge, north_edge - north)
            if clip.epsg == epsg and room >= LEAST_MARGIN_M + 20:
                return self._open(clip)
        plane = SitePlane(lon, lat)
        half = span_m / 2
        lons, lats = plane.to_lonlat(*_corners(half))
        asking()
        return self._ask(float(lons.min()), float(lats.min()), float(lons.max()), float(lats.max()), 0.0)

    def under(self, boundary: Boundary, asking: Callable[[], None]) -> ElevationClip:
        """The ground an outline needs, with a margin all round."""
        epsg, box = whole_meter_box(*boundary.bounds, LEAST_MARGIN_M)
        for clip in self._shipped:
            if clip.epsg == epsg and _inside(box, clip.box):
                return self._open(clip)
        asking()
        return self._ask(*boundary.bounds, MARGIN_M)

    def _ask(self, west: float, south: float, east: float, north: float, margin_m: float) -> ElevationClip:
        if self._usgs is None:
            raise SourceError(
                "unavailable",
                "This desk is set to work without the network, and this ground is not on it.",
                can_retry=False,
            )
        with self._one_at_a_time:
            return self._usgs.clip(west, south, east, north, margin_m)

    @staticmethod
    def _open(clip: _Shipped) -> ElevationClip:
        surveys = clip.notes["surveys"]
        assert isinstance(surveys, list)
        return ElevationClip(
            tiff=(GROUND / f"{clip.key}.tif").read_bytes(),
            epsg=clip.epsg,
            fetched_on=str(clip.notes["fetched_on"]),
            surveys=tuple(Survey(**survey) for survey in surveys),
            empty_share=float(str(clip.notes["empty_share"])),
        )


def _corners(half: float) -> tuple[Array, Array]:
    return np.array([-half, half, half, -half]), np.array([half, half, -half, -half])


def _inside(box: tuple[float, float, float, float], outer: tuple[float, float, float, float]) -> bool:
    return outer[0] <= box[0] and outer[1] <= box[1] and box[2] <= outer[2] and box[3] <= outer[3]
