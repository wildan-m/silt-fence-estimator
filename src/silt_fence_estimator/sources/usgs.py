"""Bare-earth elevation from the USGS 3D Elevation Program (3DEP), as one small GeoTIFF per site.

The dynamic service mixes every resolution USGS holds and fills the gaps of the finer data with coarser
data without saying so. A 10 m surface looks smooth and convincing at 1 m, and it is useless for deciding
which way water crosses a line. So the request names the sources it accepts (cells of 1 m or finer), and
ground without them comes back empty, which the measuring step treats as missing.

Requests are aligned to whole meters of the UTM grid the data is made on, so cells arrive as they were
published and not as new ones worked out between them.
"""

import json
import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime
from threading import Lock

import httpx2
import numpy as np
import rasterio
from pyproj import CRS, Proj
from rasterio.errors import RasterioError
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from silt_fence_estimator.sources.cache import DiskCache
from silt_fence_estimator.sources.errors import SourceError
from silt_fence_estimator.sources.http import careful_get

SERVICE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer"
SERVICE_NAME = "The USGS elevation service"
CREDIT = "U.S. Geological Survey, 3D Elevation Program (3DEP), 1 m bare-earth elevation"
# What USGS asks to be printed wherever its data go out again: on a quote, for instance.
CITATION = "Map services and data available from U.S. Geological Survey, National Geospatial Program."
LICENSE = "Public domain (USGS)"
NO_VALUE = -999_999
FINEST_ACCEPTED_M = 1.0
LARGEST_SIDE_M = 2_000
TIMEOUT = httpx2.Timeout(75.0, connect=10.0)

# The lower 48 states. The desk works in the Southeast; the data and the projection hold for all of them.
COVERAGE = (-125.0, 24.3, -66.5, 49.5)


@dataclass(frozen=True)
class Survey:
    """The lidar survey behind a clip, as the USGS catalog describes it."""

    project: str
    surveyed_from: str
    surveyed_to: str
    published: str
    vertical_datum: str


@dataclass(frozen=True)
class ElevationClip:
    """A square of ground: a compact GeoTIFF in centimeters, and where it came from."""

    tiff: bytes
    epsg: int
    fetched_on: str
    surveys: tuple[Survey, ...]
    empty_share: float


def utm_zone_epsg(lon: float) -> int:
    """EPSG code of the NAD83 / UTM zone that holds this longitude."""
    return 26_900 + math.floor((lon + 180) / 6) + 1


def whole_meter_box(
    lon_min: float, lat_min: float, lon_max: float, lat_max: float, margin_m: float
) -> tuple[int, tuple[int, int, int, int]]:
    """The UTM zone and the smallest box on whole meters that holds the area plus a margin."""
    epsg = utm_zone_epsg((lon_min + lon_max) / 2)
    projection = Proj(CRS.from_epsg(epsg))
    lons = np.array([lon_min, lon_max, lon_max, lon_min])
    lats = np.array([lat_min, lat_min, lat_max, lat_max])
    east, north = projection(lons, lats)
    return epsg, (
        math.floor(float(np.min(east)) - margin_m),
        math.floor(float(np.min(north)) - margin_m),
        math.ceil(float(np.max(east)) + margin_m),
        math.ceil(float(np.max(north)) + margin_m),
    )


class UsgsElevation:
    """Fetches clips, keeps every one it fetched, and says plainly when it cannot."""

    def __init__(
        self,
        client: httpx2.Client,
        cache: DiskCache,
        *,
        pause: Callable[[float], None] | None = None,
    ) -> None:
        self._client = client
        self._cache = cache
        self._turn = Lock()  # one request at a time, also when two people add a site at the same moment
        self._pause = {} if pause is None else {"pause": pause}

    def clip(self, lon_min: float, lat_min: float, lon_max: float, lat_max: float, margin_m: float) -> ElevationClip:
        west, south, east, north = COVERAGE
        if not (west <= lon_min <= lon_max <= east and south <= lat_min <= lat_max <= north):
            raise SourceError(
                "outside",
                f"{(lat_min + lat_max) / 2:.4f}, {(lon_min + lon_max) / 2:.4f} is outside the lower 48 "
                "states, where the 1 m elevation data is.",
                can_retry=False,
            )
        epsg, box = whole_meter_box(lon_min, lat_min, lon_max, lat_max, margin_m)
        width, height = box[2] - box[0], box[3] - box[1]
        if max(width, height) > LARGEST_SIDE_M:
            raise SourceError(
                "outside",
                f"The ground asked for is {max(width, height):,} m across. The largest clip is {LARGEST_SIDE_M:,} m.",
                can_retry=False,
            )
        with self._turn:
            return self._kept_or_fetched(epsg, box)

    def _kept_or_fetched(self, epsg: int, box: tuple[int, int, int, int]) -> ElevationClip:
        key = DiskCache.key({"service": SERVICE, "epsg": epsg, "box": box, "finest": FINEST_ACCEPTED_M})
        clip = self._read_cache(key)
        if clip is not None:
            if clip.surveys:
                return clip
            clip = replace(clip, surveys=self._surveys(epsg, box))  # the catalog was down the first time
        else:
            clip = self._fetch(epsg, box)
            self._cache.put(key, ".tif", clip.tiff)
        notes = {
            "epsg": clip.epsg,
            "fetched_on": clip.fetched_on,
            "empty_share": clip.empty_share,
            "surveys": [asdict(survey) for survey in clip.surveys],
        }
        self._cache.put(key, ".json", json.dumps(notes, indent=1).encode())
        return clip

    def _read_cache(self, key: str) -> ElevationClip | None:
        tiff, notes = self._cache.get(key, ".tif"), self._cache.get(key, ".json")
        if tiff is None or notes is None:
            return None
        saved = json.loads(notes)
        return ElevationClip(
            tiff=tiff,
            epsg=saved["epsg"],
            fetched_on=saved["fetched_on"],
            surveys=tuple(Survey(**survey) for survey in saved["surveys"]),
            empty_share=saved["empty_share"],
        )

    def _fetch(self, epsg: int, box: tuple[int, int, int, int]) -> ElevationClip:
        rule = {
            "mosaicMethod": "esriMosaicAttribute",
            "where": f"LowPS <= {FINEST_ACCEPTED_M:g}",
            "sortField": "Best",
            "sortValue": "0",
            "ascending": True,
            "mosaicOperation": "MT_FIRST",
        }
        answer = careful_get(
            self._client,
            f"{SERVICE}/exportImage",
            {
                "bbox": ",".join(str(edge) for edge in box),
                "bboxSR": str(epsg),
                "imageSR": str(epsg),
                "size": f"{box[2] - box[0]},{box[3] - box[1]}",
                "format": "tiff",
                "pixelType": "F32",
                "noData": str(NO_VALUE),
                "interpolation": "RSP_NearestNeighbor",
                "mosaicRule": json.dumps(rule),
                "f": "image",
            },
            service=SERVICE_NAME,
            timeout=TIMEOUT,
            **self._pause,
        )
        heights = _read_heights(answer.content, box)
        empty = float(np.isnan(heights).mean())
        if empty > 0.98:
            raise SourceError(
                "no_match",
                "USGS has no 1 m elevation data for this place yet, and coarser data cannot settle "
                "which way water crosses a line.",
                can_retry=False,
            )
        return ElevationClip(
            tiff=write_compact(heights, epsg, box[0], box[3]),
            epsg=epsg,
            fetched_on=datetime.now(UTC).date().isoformat(),
            surveys=self._surveys(epsg, box),
            empty_share=round(empty, 4),
        )

    def _surveys(self, epsg: int, box: tuple[int, int, int, int]) -> tuple[Survey, ...]:
        """Which lidar projects cover the box. A clip is still good without this, so a fault is not fatal."""
        envelope = {
            "xmin": box[0],
            "ymin": box[1],
            "xmax": box[2],
            "ymax": box[3],
            "spatialReference": {"wkid": epsg},
        }
        try:
            answer = careful_get(
                self._client,
                f"{SERVICE}/query",
                {
                    "geometry": json.dumps(envelope),
                    "geometryType": "esriGeometryEnvelope",
                    "spatialRel": "esriSpatialRelIntersects",
                    "where": f"Category = 1 AND LowPS <= {FINEST_ACCEPTED_M:g}",
                    "outFields": "Name,StartDate,EndDate,pubdate,VerticalDatum,Best",
                    "returnGeometry": "false",
                    "orderByFields": "Best",
                    "f": "json",
                },
                service=SERVICE_NAME,
                timeout=TIMEOUT,
                **self._pause,
            )
            rows = answer.json()["features"]
            found = [
                Survey(
                    project=str(row["attributes"]["Name"]),
                    surveyed_from=_day(row["attributes"].get("StartDate")),
                    surveyed_to=_day(row["attributes"].get("EndDate")),
                    published=_day(row["attributes"].get("pubdate")),
                    vertical_datum=str(row["attributes"].get("VerticalDatum") or "NAVD 88"),
                )
                for row in rows
            ]
        except SourceError, KeyError, TypeError, ValueError:
            return ()
        return tuple(dict.fromkeys(found))


def _day(raw: object) -> str:
    """The catalog writes days as 20181127, sometimes as a bare year."""
    text = str(raw or "").strip()
    if len(text) == 8 and text.isdigit():
        try:
            return date(int(text[:4]), int(text[4:6]), int(text[6:])).isoformat()
        except ValueError:
            return text
    return text


def box_of(tiff: bytes) -> tuple[int, tuple[float, float, float, float]]:
    """The UTM zone of a clip and its west, south, east and north edges in meters."""
    with MemoryFile(tiff) as memory, memory.open() as raster:
        edges = raster.bounds
        return int(raster.crs.to_epsg()), (edges.left, edges.bottom, edges.right, edges.top)


def _read_heights(content: bytes, box: tuple[int, int, int, int]) -> np.ndarray:
    if content[:4] not in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        raise SourceError(
            "bad_answer",
            f"{SERVICE_NAME} answered with something other than elevation. Try again in a minute.",
            can_retry=True,
        )
    try:
        with MemoryFile(content) as memory, memory.open() as raster:
            heights = raster.read(1).astype(np.float64)
            corner = (raster.transform.c, raster.transform.f)
            no_value = raster.nodata
    except RasterioError as fault:
        raise SourceError(
            "bad_answer", f"{SERVICE_NAME} sent a file that could not be read.", can_retry=True
        ) from fault
    if heights.shape != (box[3] - box[1], box[2] - box[0]) or corner != (box[0], box[3]):
        raise SourceError(
            "bad_answer", f"{SERVICE_NAME} sent a different piece of ground than asked for.", can_retry=True
        )
    if no_value is not None:
        heights[heights == no_value] = np.nan
    heights[(heights < -500) | (heights > 9_000)] = np.nan
    return np.asarray(heights)


def write_compact(heights: np.ndarray, epsg: int, west: float, north: float, cell: float = 1.0) -> bytes:
    """Store heights as whole centimeters: a third of the size, and finer than the survey can tell."""
    whole = np.where(np.isnan(heights), NO_VALUE, np.round(heights * 100)).astype(np.int32)
    with MemoryFile() as memory:
        with memory.open(
            driver="GTiff",
            width=whole.shape[1],
            height=whole.shape[0],
            count=1,
            dtype="int32",
            crs=rasterio.crs.CRS.from_epsg(epsg),
            transform=from_origin(west, north, cell, cell),
            nodata=NO_VALUE,
            compress="deflate",
            predictor=2,
            zlevel=9,
        ) as raster:
            raster.write(whole, 1)
            raster.scales = (0.01,)
            raster.units = ("meter",)
        return bytes(memory.read())
