"""The two public services, answered by stubs: what comes back, what is kept, and what is said when it goes wrong."""

import json
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from typing import Any

import httpx2
import numpy as np
import pytest
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from silt_fence_estimator.method.ground import read_geotiff
from silt_fence_estimator.sources import CensusGeocoder, DiskCache, SourceError, UsgsElevation
from silt_fence_estimator.sources.usgs import NO_VALUE

PLACE = (-83.281, 33.719, -83.279, 33.721)
Answer = Callable[[httpx2.Request], httpx2.Response]


class Service:
    """Answers from a list, the last one for ever, and remembers what it was asked."""

    def __init__(self, *answers: Answer | httpx2.Response | Exception) -> None:
        self.answers = list(answers)
        self.asked: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.asked.append(request)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, httpx2.Response) else answer(request)

    @property
    def client(self) -> httpx2.Client:
        return httpx2.Client(transport=httpx2.MockTransport(self))


def ground(request: httpx2.Request, height_m: float = 150.0) -> httpx2.Response:
    """What the USGS service does: a raster of the asked size, or a list of surveys."""
    if request.url.path.endswith("/query"):
        survey = {"Name": "Test Survey 1", "StartDate": "20190105", "EndDate": "20190212", "pubdate": "2020"}
        return httpx2.Response(200, json={"features": [{"attributes": survey}]})
    west, south, east, north = (int(edge) for edge in request.url.params["bbox"].split(","))
    heights = np.full((north - south, east - west), height_m)
    heights[:, 0] = np.nan
    return httpx2.Response(200, content=as_served(heights, int(request.url.params["imageSR"]), west, north))


def as_served(heights: np.ndarray, epsg: int, west: float, north: float) -> bytes:
    """A raster the way the service sends it: 32 bit floats in meters."""
    rows, columns = heights.shape
    with MemoryFile() as memory:
        with memory.open(
            driver="GTiff",
            width=columns,
            height=rows,
            count=1,
            dtype="float32",
            crs=f"EPSG:{epsg}",
            transform=from_origin(west, north, 1, 1),
            nodata=NO_VALUE,
        ) as raster:
            raster.write(np.where(np.isnan(heights), NO_VALUE, heights).astype(np.float32), 1)
        return bytes(memory.read())


def usgs(service: Service, folder: Path) -> tuple[UsgsElevation, list[float]]:
    waits: list[float] = []
    return UsgsElevation(service.client, DiskCache(folder), pause=waits.append), waits


def test_a_clip_is_asked_for_once_and_then_read_from_disk(tmp_path: Path) -> None:
    service = Service(ground)
    source, _ = usgs(service, tmp_path)
    first = source.clip(*PLACE, 50)
    assert len(service.asked) == 2  # the raster, and which survey it is from
    assert usgs(service, tmp_path)[0].clip(*PLACE, 50) == first
    assert len(service.asked) == 2
    assert first.surveys[0].surveyed_from == "2019-01-05"
    assert 0 < first.empty_share < 0.02


def test_people_at_the_same_moment_are_served_one_request_at_a_time(tmp_path: Path) -> None:
    going = Lock()
    side_by_side: list[str] = []

    def slow_ground(request: httpx2.Request) -> httpx2.Response:
        alone = going.acquire(blocking=False)
        if not alone:
            side_by_side.append(request.url.path)
            return ground(request)
        time.sleep(0.05)
        going.release()
        return ground(request)

    service = Service(slow_ground)
    source, _ = usgs(service, tmp_path)
    farther_north = (PLACE[0], PLACE[1] + 0.01, PLACE[2], PLACE[3] + 0.01)
    with ThreadPoolExecutor(4) as people:
        asked = [people.submit(source.clip, *place, 50) for place in (PLACE, farther_north, PLACE, farther_north)]
    assert not side_by_side
    assert len(service.asked) == 4  # two places, for each the raster and its surveys
    assert asked[0].result() == asked[2].result() != asked[1].result()


def test_only_one_meter_data_is_accepted_on_whole_meters(tmp_path: Path) -> None:
    service = Service(ground)
    usgs(service, tmp_path)[0].clip(*PLACE, 50)
    asked = service.asked[0].url.params
    west, south, east, north = (int(edge) for edge in asked["bbox"].split(","))
    assert asked["size"] == f"{east - west},{north - south}"
    assert json.loads(asked["mosaicRule"])["where"] == "LowPS <= 1"
    assert asked["interpolation"] == "RSP_NearestNeighbor"


def test_heights_come_back_to_the_centimeter_with_their_gaps(tmp_path: Path) -> None:
    clip = usgs(Service(lambda request: ground(request, 123.456)), tmp_path)[0].clip(*PLACE, 50)
    heights, _, _, _, cell = read_geotiff(clip.tiff)
    assert cell == 1.0
    assert np.isnan(heights[:, 0]).all()
    assert np.allclose(heights[:, 1:], 123.46)


def test_the_catalog_being_down_does_not_cost_the_ground_and_is_asked_again(tmp_path: Path) -> None:
    down = Service(lambda request: httpx2.Response(503) if request.url.path.endswith("/query") else ground(request))
    assert usgs(down, tmp_path)[0].clip(*PLACE, 50).surveys == ()
    up = Service(ground)
    assert usgs(up, tmp_path)[0].clip(*PLACE, 50).surveys[0].project == "Test Survey 1"
    assert [request.url.path.rsplit("/", 1)[-1] for request in up.asked] == ["query"]


FAULTS: list[tuple[Any, str, bool, list[float], str]] = [
    (httpx2.ReadTimeout("slow"), "timeout", True, [2.0, 6.0], "did not answer in time"),
    (httpx2.ConnectError("no route"), "unavailable", True, [2.0, 6.0], "could not be reached"),
    (httpx2.Response(502), "unavailable", True, [2.0, 6.0], "has a fault at the moment (HTTP 502)"),
    (httpx2.Response(429), "busy", True, [], "asked us to slow down"),
    (httpx2.Response(400), "bad_answer", False, [], "refused the request (HTTP 400)"),
]


@pytest.mark.parametrize(("fault", "problem", "can_retry", "waits", "words"), FAULTS)
def test_every_fault_of_the_elevation_service_has_its_own_message(
    tmp_path: Path, fault: Any, problem: str, can_retry: bool, waits: list[float], words: str
) -> None:
    source, waited = usgs(Service(fault), tmp_path)
    with pytest.raises(SourceError) as refusal:
        source.clip(*PLACE, 50)
    assert (refusal.value.problem, refusal.value.can_retry, waited) == (problem, can_retry, waits)
    assert words in refusal.value.message


def test_a_fault_that_passes_is_not_shown(tmp_path: Path) -> None:
    source, waited = usgs(Service(httpx2.Response(502), httpx2.ReadTimeout("slow"), ground), tmp_path)
    assert source.clip(*PLACE, 50).empty_share < 0.02
    assert waited == [2.0, 6.0]


def test_a_page_of_html_or_the_wrong_ground_is_not_taken_for_elevation(tmp_path: Path) -> None:
    source, _ = usgs(Service(httpx2.Response(200, text="<html>down for maintenance</html>")), tmp_path)
    with pytest.raises(SourceError, match="something other than elevation"):
        source.clip(*PLACE, 50)
    elsewhere = as_served(np.zeros((10, 10)), 26917, 0, 10)
    source, _ = usgs(Service(httpx2.Response(200, content=elsewhere)), tmp_path)
    with pytest.raises(SourceError, match="a different piece of ground"):
        source.clip(*PLACE, 50)
    assert not list(tmp_path.rglob("*.tif"))  # nothing wrong was kept


def test_a_place_without_one_meter_data_is_told_apart_from_a_fault(tmp_path: Path) -> None:
    source, _ = usgs(Service(lambda request: ground(request, float("nan"))), tmp_path)
    with pytest.raises(SourceError, match="no 1 m elevation data for this place yet") as refusal:
        source.clip(*PLACE, 50)
    assert (refusal.value.problem, refusal.value.can_retry) == ("no_match", False)


def test_a_place_outside_the_lower_48_is_never_asked_for(tmp_path: Path) -> None:
    service = Service(ground)
    with pytest.raises(SourceError, match="outside the lower 48"):
        usgs(service, tmp_path)[0].clip(-0.13, 51.5, -0.12, 51.51, 50)
    with pytest.raises(SourceError, match="The largest clip is 2,000 m"):
        usgs(service, tmp_path)[0].clip(-83.4, 33.6, -83.2, 33.8, 50)
    assert not service.asked


# ---- addresses


def matched(*addresses: str) -> httpx2.Response:
    rows = [{"matchedAddress": address, "coordinates": {"x": -83.28, "y": 33.72}} for address in addresses]
    return httpx2.Response(200, json={"result": {"addressMatches": rows}})


def census(service: Service, folder: Path) -> CensusGeocoder:
    return CensusGeocoder(service.client, DiskCache(folder, max_age_days=30), pause=lambda _: None)


def test_an_address_is_asked_for_once_however_it_is_typed(tmp_path: Path) -> None:
    service = Service(matched("100 TEST RD, TESTVILLE, GA, 30000"))
    first = census(service, tmp_path).find("100 Test Rd, Testville GA")
    again = census(service, tmp_path).find("  100 test rd,   testville ga ")
    assert first == again
    assert len(service.asked) == 1
    assert dict(service.asked[0].url.params) == {
        "address": "100 Test Rd, Testville GA",
        "benchmark": "Public_AR_Current",
        "format": "json",
    }


def test_an_answer_is_asked_for_again_after_thirty_days(tmp_path: Path) -> None:
    service = Service(matched("100 TEST RD, TESTVILLE, GA, 30000"))
    census(service, tmp_path).find("100 Test Rd")
    for file in tmp_path.rglob("*.json"):
        month_ago = time.time() - 31 * 86_400
        os.utime(file, (month_ago, month_ago))
    census(service, tmp_path).find("100 Test Rd")
    assert len(service.asked) == 2


def test_an_unknown_address_says_what_to_do_instead(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="use coordinates instead") as refusal:
        census(Service(matched()), tmp_path).find("1 Nowhere Ln")
    assert refusal.value.problem == "no_match"


@pytest.mark.parametrize("answer", [httpx2.Response(200, text="oops"), httpx2.Response(200, json={"result": {}})])
def test_a_garbled_answer_is_not_kept(tmp_path: Path, answer: httpx2.Response) -> None:
    with pytest.raises(SourceError, match="could not be read"):
        census(Service(answer), tmp_path).find("100 Test Rd")
    assert not list(tmp_path.rglob("*.json"))


def test_a_silent_geocoder_is_a_clear_message(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="The Census geocoder did not answer in time") as refusal:
        census(Service(httpx2.ReadTimeout("slow")), tmp_path).find("100 Test Rd")
    assert refusal.value.can_retry
