"""Turns a US street address into coordinates with the Census Bureau's public geocoder.

The coordinates are worked out along the address range of a street, not read off a building, so they are
good enough to open the right piece of ground and never good enough to place a boundary.
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass

import httpx2

from silt_fence_estimator.sources.cache import DiskCache
from silt_fence_estimator.sources.errors import SourceError
from silt_fence_estimator.sources.http import careful_get

SERVICE = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
SERVICE_NAME = "The Census geocoder"
BENCHMARK = "Public_AR_Current"
TIMEOUT = httpx2.Timeout(30.0, connect=10.0)
LONGEST_ADDRESS = 200


@dataclass(frozen=True)
class AddressMatch:
    address: str
    lon: float
    lat: float


class CensusGeocoder:
    def __init__(
        self,
        client: httpx2.Client,
        cache: DiskCache,
        *,
        pause: Callable[[float], None] | None = None,
    ) -> None:
        self._client = client
        self._cache = cache
        self._pause = {} if pause is None else {"pause": pause}

    def find(self, address: str) -> list[AddressMatch]:
        """Every match for a one-line address, best first. Raises SourceError when there is none."""
        asked = " ".join(address.split())
        if not asked:
            raise SourceError("no_match", "Type an address first.", can_retry=False)
        if len(asked) > LONGEST_ADDRESS:
            raise SourceError("no_match", "That is too long to be one address.", can_retry=False)
        key = DiskCache.key({"service": SERVICE, "benchmark": BENCHMARK, "address": asked.upper()})
        kept = self._cache.get(key, ".json")
        if kept is None:
            matches = self._ask(asked)
            self._cache.put(key, ".json", json.dumps([asdict(match) for match in matches]).encode())
        else:
            matches = [AddressMatch(**match) for match in json.loads(kept)]
        if not matches:
            raise SourceError(
                "no_match",
                "The Census geocoder does not know this address. New roads can take a year to appear: "
                "use coordinates instead.",
                can_retry=False,
            )
        return matches

    def _ask(self, address: str) -> list[AddressMatch]:
        answer = careful_get(
            self._client,
            SERVICE,
            {"address": address, "benchmark": BENCHMARK, "format": "json"},
            service=SERVICE_NAME,
            timeout=TIMEOUT,
            **self._pause,
        )
        try:
            rows = answer.json()["result"]["addressMatches"]
            return [
                AddressMatch(
                    address=str(row["matchedAddress"]),
                    lon=float(row["coordinates"]["x"]),
                    lat=float(row["coordinates"]["y"]),
                )
                for row in rows
            ]
        except (KeyError, TypeError, ValueError) as fault:
            raise SourceError(
                "bad_answer",
                f"{SERVICE_NAME} sent an answer that could not be read. Try again in a minute.",
                can_retry=True,
            ) from fault
