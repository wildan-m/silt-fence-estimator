"""Sites and everything that happens to them before a quote: outline, ground, measuring, editing."""

import json
import sqlite3
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, TypeAdapter, computed_field

from silt_fence_estimator.desk.plan import Change, Stretch, Totals, changes, checked, totals
from silt_fence_estimator.desk.result import Result, first_plan
from silt_fence_estimator.desk.store import Store, new_id, now, stamp
from silt_fence_estimator.desk.terrain import draw_terrain
from silt_fence_estimator.method.boundary import Boundary, from_geojson
from silt_fence_estimator.sources.usgs import ElevationClip, box_of, whole_meter_box

STRETCHES = TypeAdapter(tuple[Stretch, ...])
CHANGES = TypeAdapter(list[Change])

State = Literal["new", "measuring", "failed", "undecided", "measured", "edited", "quoted", "expired"]


class NotFound(LookupError):
    """There is no such site, or it has not come that far."""


class Conflict(Exception):
    """Somebody else got there first. `detail` is what the person has to know before going on."""

    def __init__(self, code: str, message: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail or {}


class SavedPlan(BaseModel):
    id: int
    measurement_id: int
    version: int
    saved_at: str
    saved_by: str
    stretches: tuple[Stretch, ...]
    changes: list[Change]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def totals(self) -> Totals:
        return totals(self.stretches)


def create_site(
    store: Store, name: str, place: str, lon: float, lat: float, person: str, on: datetime | None = None
) -> int:
    with store.write() as db:
        return new_id(
            db.execute(
                "INSERT INTO sites (name, place, lon, lat, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?)",
                (name, place, lon, lat, stamp(on or now()), person),
            )
        )


def site_row(db: sqlite3.Connection, site_id: int) -> sqlite3.Row:
    row: sqlite3.Row | None = db.execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone()
    if row is None:
        raise NotFound("There is no such site.")
    return row


def set_boundary(store: Store, site_id: int, boundary: Boundary, came_from: str) -> None:
    """A new outline starts the measuring over. Old measurements, plans and quotes stay where they are."""
    with store.write() as db:
        site_row(db, site_id)
        _refuse_while_running(db, site_id)
        db.execute(
            "UPDATE sites SET boundary = ?, boundary_from = ?, measurement_id = NULL WHERE id = ?",
            (json.dumps(boundary.geojson()), came_from, site_id),
        )


def _refuse_while_running(db: sqlite3.Connection, site_id: int) -> None:
    if db.execute("SELECT 1 FROM jobs WHERE site_id = ? AND state = 'running'", (site_id,)).fetchone():
        raise Conflict("measuring", "This site is being measured right now. Wait until it is done.")


def store_ground(store: Store, site_id: int, clip: ElevationClip) -> int:
    shade, terrain = draw_terrain(clip.tiff)
    _, (west, south, east, north) = box_of(clip.tiff)
    with store.write() as db:
        ground_id = new_id(
            db.execute(
                "INSERT INTO grounds (tiff, epsg, west, south, east, north, fetched_on, surveys, shade, terrain)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    clip.tiff,
                    clip.epsg,
                    west,
                    south,
                    east,
                    north,
                    clip.fetched_on,
                    json.dumps([[s.project, s.surveyed_from, s.surveyed_to] for s in clip.surveys]),
                    shade,
                    json.dumps(terrain, separators=(",", ":")),
                ),
            )
        )
        db.execute("UPDATE sites SET ground_id = ? WHERE id = ?", (ground_id, site_id))
        return ground_id


def ground_holds(ground: sqlite3.Row, boundary: Boundary, margin_m: float) -> bool:
    """Whether a stored piece of ground reaches past the outline by a margin on every side."""
    epsg, (west, south, east, north) = whole_meter_box(*boundary.bounds, margin_m)
    return bool(
        epsg == ground["epsg"]
        and ground["west"] <= west
        and ground["south"] <= south
        and east <= ground["east"]
        and north <= ground["north"]
    )


def site_boundary(row: sqlite3.Row) -> Boundary:
    if row["boundary"] is None:
        raise NotFound("This site has no outline yet.")
    return from_geojson(json.loads(row["boundary"]))


def store_measurement(
    store: Store,
    site_id: int,
    ground_id: int,
    boundary: Boundary,
    result: Result,
    person: str,
    on: datetime | None = None,
) -> int:
    plan = first_plan(result)
    with store.write() as db:
        moment = stamp(on or now())
        measurement_id = new_id(
            db.execute(
                "INSERT INTO measurements (site_id, ground_id, boundary, result, made_at, made_by)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (site_id, ground_id, json.dumps(boundary.geojson()), result.model_dump_json(), moment, person),
            )
        )
        db.execute(
            "INSERT INTO plans (measurement_id, version, stretches, changes, saved_at, saved_by)"
            " VALUES (?, 1, ?, '[]', ?, ?)",
            (measurement_id, STRETCHES.dump_json(plan).decode(), moment, person),
        )
        db.execute("UPDATE sites SET measurement_id = ? WHERE id = ?", (measurement_id, site_id))
        return measurement_id


def measurement_of(db: sqlite3.Connection, site: sqlite3.Row) -> tuple[sqlite3.Row, Result]:
    if site["measurement_id"] is None:
        raise NotFound("This site has not been measured yet.")
    row = db.execute("SELECT * FROM measurements WHERE id = ?", (site["measurement_id"],)).fetchone()
    return row, Result.model_validate_json(row["result"])


def plan_versions(db: sqlite3.Connection, measurement_id: int) -> list[SavedPlan]:
    """Every version, the newest first."""
    rows = db.execute("SELECT * FROM plans WHERE measurement_id = ? ORDER BY version DESC", (measurement_id,))
    return [_plan(row) for row in rows]


def latest_plan(db: sqlite3.Connection, measurement_id: int) -> SavedPlan:
    row = db.execute(
        "SELECT * FROM plans WHERE measurement_id = ? ORDER BY version DESC LIMIT 1", (measurement_id,)
    ).fetchone()
    return _plan(row)


def _plan(row: sqlite3.Row) -> SavedPlan:
    return SavedPlan(
        id=row["id"],
        measurement_id=row["measurement_id"],
        version=row["version"],
        saved_at=row["saved_at"],
        saved_by=row["saved_by"],
        stretches=STRETCHES.validate_json(row["stretches"]),
        changes=CHANGES.validate_json(row["changes"]),
    )


def save_plan(
    store: Store,
    site_id: int,
    measurement_id: int,
    base_version: int,
    stretches: tuple[Stretch, ...],
    person: str,
    on: datetime | None = None,
) -> SavedPlan:
    """Store a new version, if nobody has stored one since this person started from `base_version`."""
    with store.write() as db:
        site = site_row(db, site_id)
        if site["measurement_id"] != measurement_id:
            raise Conflict("measured_again", "The site was measured again since you opened it. Load it once more.")
        _, result = measurement_of(db, site)
        current = latest_plan(db, measurement_id)
        lengths = [ring.length_ft for ring in result.rings]
        plan = checked(stretches, lengths)
        if current.version != base_version:
            if current.stretches == plan:
                return current  # the same save sent twice, or two people who came to the same plan
            raise Conflict(
                "newer_plan",
                f"{current.saved_by} saved another version of this plan while you were working on yours. "
                "Yours is still on your screen and has not been stored.",
                {"version": current.version, "saved_by": current.saved_by, "saved_at": current.saved_at},
            )
        what = changes(current.stretches, plan, lengths)
        if not what:
            return current
        db.execute(
            "INSERT INTO plans (measurement_id, version, stretches, changes, saved_at, saved_by)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                measurement_id,
                current.version + 1,
                STRETCHES.dump_json(plan).decode(),
                CHANGES.dump_json(what).decode(),
                stamp(on or now()),
                person,
            ),
        )
        return latest_plan(db, measurement_id)


def state_of(db: sqlite3.Connection, site: sqlite3.Row, today: date) -> State:
    """Where a site stands, worked out from what is stored and never stored itself."""
    job = db.execute("SELECT state FROM jobs WHERE site_id = ? ORDER BY id DESC LIMIT 1", (site["id"],)).fetchone()
    if job and job["state"] == "running":
        return "measuring"
    if site["measurement_id"] is None:
        return "failed" if job and job["state"] == "failed" else "new"
    plan = latest_plan(db, site["measurement_id"])
    quote = db.execute(
        "SELECT plan_id, expires_on FROM quotes WHERE site_id = ? ORDER BY version DESC LIMIT 1", (site["id"],)
    ).fetchone()
    if quote and quote["plan_id"] == plan.id:
        return "quoted" if quote["expires_on"] >= today.isoformat() else "expired"
    if plan.totals.undecided_ft:
        return "undecided"
    return "edited" if plan.version > 1 else "measured"
