"""Fetch the committed elevation clips again from USGS. Run by hand, once: the clips are part of the repository.

    uv run python tools/fetch_ground.py CACHE_FOLDER [KEY ...]

One request for the ground and one for its survey dates per site, one after the other, with a pause between.
"""

import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

import httpx2

from silt_fence_estimator.accuracy.real import CLIP_MARGIN_M, REPORTED, TUNING
from silt_fence_estimator.sources import DiskCache, SourceError, UsgsElevation
from silt_fence_estimator.sources.http import USER_AGENT
from silt_fence_estimator.sources.usgs import CREDIT, LICENSE, SERVICE

GROUND = Path(__file__).parents[1] / "src/silt_fence_estimator/data/ground"
PAUSE_S = 4


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cache, wanted = DiskCache(Path(sys.argv[1])), set(sys.argv[2:])
    index_file = GROUND / "index.json"
    index = json.loads(index_file.read_text()) if index_file.exists() else {}
    with httpx2.Client(headers={"User-Agent": USER_AGENT}) as client:
        usgs = UsgsElevation(client, cache)
        for site in (*REPORTED, *TUNING):
            if (wanted and site.key not in wanted) or (not wanted and site.key in index):
                continue
            points = [point for ring in site.rings_lonlat() for point in ring]
            lons, lats = [p[0] for p in points], [p[1] for p in points]
            try:
                clip = usgs.clip(min(lons), min(lats), max(lons), max(lats), CLIP_MARGIN_M)
            except SourceError as fault:
                print(f"{site.key}: {fault.problem}: {fault.message}")
                return 1
            (GROUND / f"{site.key}.tif").write_bytes(clip.tiff)
            index[site.key] = {
                "place": site.name,
                "epsg": clip.epsg,
                "source": SERVICE,
                "credit": CREDIT,
                "license": LICENSE,
                "fetched_on": clip.fetched_on,
                "surveys": [asdict(survey) for survey in clip.surveys],
                "empty_share": clip.empty_share,
            }
            index_file.write_text(json.dumps(index, indent=1, sort_keys=True) + "\n")
            print(f"{site.key}: {len(clip.tiff):,} bytes, empty {clip.empty_share:.1%}, {clip.surveys}")
            time.sleep(PAUSE_S)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
