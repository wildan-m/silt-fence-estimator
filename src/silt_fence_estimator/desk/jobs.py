"""Work that takes longer than a click: fetching ground and measuring. It runs beside the server and reports back."""

import json
import logging
import sqlite3
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Literal

from pydantic import BaseModel

from silt_fence_estimator.desk.ground import LEAST_MARGIN_M, GroundLibrary
from silt_fence_estimator.desk.result import as_result
from silt_fence_estimator.desk.sites import (
    Conflict,
    ground_holds,
    site_boundary,
    site_row,
    store_ground,
    store_measurement,
)
from silt_fence_estimator.desk.store import Store, new_id, now, stamp
from silt_fence_estimator.method.ground import ground_from_geotiff
from silt_fence_estimator.method.measure import drained_m2, measure
from silt_fence_estimator.method.plane import SitePlane
from silt_fence_estimator.sources import SourceError

log = logging.getLogger(__name__)

Kind = Literal["ground", "measure"]
Tell = Callable[[str, float], None]

# What each step is called on the screen, and where it begins and ends on the bar.
STEPS: dict[str, tuple[str, float, float]] = {
    "start": ("Opening the ground on file", 0.0, 0.02),
    "ground": ("Getting the ground from USGS", 0.02, 0.35),
    "drawing": ("Drawing contours and shading", 0.35, 0.45),
    "reading": ("Reading the slope along the outline", 0.45, 0.8),
    "joining": ("Joining stations into runs", 0.8, 0.85),
    "water": ("Following the water to the outline", 0.85, 0.97),
    "storing": ("Saving", 0.97, 1.0),
}


class Problem(BaseModel):
    code: str
    message: str
    can_retry: bool


class Job(BaseModel):
    id: int
    kind: Kind
    state: Literal["running", "done", "failed"]
    step: str
    share: float
    problem: Problem | None


def last_job(db: sqlite3.Connection, site_id: int) -> Job | None:
    row = db.execute("SELECT * FROM jobs WHERE site_id = ? ORDER BY id DESC LIMIT 1", (site_id,)).fetchone()
    if row is None:
        return None
    problem = Problem.model_validate_json(row["problem"]) if row["problem"] else None
    return Job(
        id=row["id"], kind=row["kind"], state=row["state"], step=row["step"], share=row["share"], problem=problem
    )


class Bench:
    """Runs the jobs, two at a time, and never two for the same site."""

    def __init__(self, store: Store, library: GroundLibrary) -> None:
        self._store = store
        self._library = library
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bench")
        with store.write() as db:
            problem = Problem(code="stopped", message="The desk was restarted before this was done.", can_retry=True)
            db.execute(
                "UPDATE jobs SET state = 'failed', problem = ?, finished_at = ? WHERE state = 'running'",
                (problem.model_dump_json(), stamp(now())),
            )

    def close(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)

    def fetch_ground(self, site_id: int, span_m: float, person: str) -> Future[None]:
        return self._start(site_id, "ground", person, lambda tell: self._ground(site_id, span_m, tell))

    def measure(self, site_id: int, person: str) -> Future[None]:
        return self._start(site_id, "measure", person, lambda tell: self._measure(site_id, person, tell))

    def _start(self, site_id: int, kind: Kind, person: str, work: Callable[[Tell], None]) -> Future[None]:
        with self._store.write() as db:
            site = site_row(db, site_id)
            if kind == "measure":
                site_boundary(site)
            try:
                job_id = new_id(
                    db.execute(
                        "INSERT INTO jobs (site_id, kind, state, step, share, started_at, started_by)"
                        " VALUES (?, ?, 'running', ?, 0, ?, ?)",
                        (site_id, kind, STEPS["start"][0], stamp(now()), person),
                    )
                )
            except sqlite3.IntegrityError as fault:
                raise Conflict("measuring", "This site is being worked on right now. Wait until it is done.") from fault
        return self._pool.submit(self._run, job_id, work)

    def _run(self, job_id: int, work: Callable[[Tell], None]) -> None:
        def tell(step: str, share: float) -> None:
            name, begins, ends = STEPS[step]
            self._update(job_id, state="running", step=name, share=round(begins + share * (ends - begins), 3))

        try:
            work(tell)
        except SourceError as fault:
            self._fail(job_id, Problem(code=fault.problem, message=fault.message, can_retry=fault.can_retry))
        except Exception:
            log.exception("job %s failed", job_id)
            message = "Something went wrong in the tool itself. The details are in its log."
            self._fail(job_id, Problem(code="fault", message=message, can_retry=True))
        else:
            self._update(job_id, state="done", step="Done", share=1.0, finished_at=stamp(now()))

    def _fail(self, job_id: int, problem: Problem) -> None:
        self._update(job_id, state="failed", problem=json.dumps(problem.model_dump()), finished_at=stamp(now()))

    def _update(self, job_id: int, **values: Any) -> None:
        columns = ", ".join(f"{name} = ?" for name in values)
        with self._store.write() as db:
            db.execute(f"UPDATE jobs SET {columns} WHERE id = ?", (*values.values(), job_id))  # noqa: S608

    def _ground(self, site_id: int, span_m: float, tell: Tell) -> None:
        with self._store.read() as db:
            site = site_row(db, site_id)
        clip = self._library.around(site["lon"], site["lat"], span_m, lambda: tell("ground", 0.0))
        tell("drawing", 0.0)
        store_ground(self._store, site_id, clip)

    def _measure(self, site_id: int, person: str, tell: Tell) -> None:
        with self._store.read() as db:
            site = site_row(db, site_id)
            boundary = site_boundary(site)
            ground = db.execute("SELECT * FROM grounds WHERE id = ?", (site["ground_id"],)).fetchone()
        if ground is not None and ground_holds(ground, boundary, LEAST_MARGIN_M):
            ground_id, tiff = int(ground["id"]), bytes(ground["tiff"])
        else:
            clip = self._library.under(boundary, lambda: tell("ground", 0.0))
            tell("drawing", 0.0)
            ground_id, tiff = store_ground(self._store, site_id, clip), clip.tiff

        read = ground_from_geotiff(tiff, SitePlane.over(boundary.rings))
        measurement = measure(boundary, read, progress=tell)
        tell("water", 0.0)
        drained = drained_m2(boundary, read, measurement.stations)
        tell("storing", 0.0)
        store_measurement(self._store, site_id, ground_id, boundary, as_result(boundary, measurement, drained), person)
