"""Fictional sites to work with from the first minute, in every state a site can be in.

The outlines are the made-up ones of the accuracy report, on the USGS clips that ship with the repository, so
seeding needs no network. Dates are counted back from today.
"""

from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from silt_fence_estimator.accuracy.real import REPORTED, TUNING, RealSite, ground_index
from silt_fence_estimator.desk import business
from silt_fence_estimator.desk.plan import FenceType, Stretch
from silt_fence_estimator.desk.pricing import FIRST_BOOK, Extras, price
from silt_fence_estimator.desk.quotes import QuoteRequest, issue_quote, latest_book, save_book
from silt_fence_estimator.desk.result import Result, as_result
from silt_fence_estimator.desk.sites import (
    create_site,
    latest_plan,
    save_plan,
    set_boundary,
    store_ground,
    store_measurement,
)
from silt_fence_estimator.desk.store import Store, now
from silt_fence_estimator.method.boundary import check
from silt_fence_estimator.method.ground import ground_from_geotiff
from silt_fence_estimator.method.measure import drained_m2, measure
from silt_fence_estimator.method.plane import SitePlane
from silt_fence_estimator.sources import ElevationClip, Survey

ONE, TWO = "Estimator 1", "Estimator 2"
NO_EXTRAS = Extras()
Edit = Callable[[Result, tuple[Stretch, ...]], tuple[Stretch, ...]]


@dataclass(frozen=True)
class Quoted:
    days_ago: int
    valid_days: int
    customer: str
    extras: Extras = NO_EXTRAS
    note: str = ""


@dataclass(frozen=True)
class SeedSite:
    clip: str
    name: str
    place: str
    days_ago: int
    by: str = ONE
    measured: bool = True
    edits: tuple[tuple[int, str, Edit], ...] = ()
    quotes: tuple[Quoted, ...] = ()


# ---- things estimators do to a plan


def decide_by_fall(_: Result, plan: tuple[Stretch, ...]) -> tuple[Stretch, ...]:
    """Settle everything still open: fence. It costs a little and is never the wrong side to err on."""
    return tuple(s.model_copy(update={"decision": "fence"}) if s.decision == "undecided" else s for s in plan)


def drop_flat(_: Result, plan: tuple[Stretch, ...]) -> tuple[Stretch, ...]:
    """Walked after rain: no water at the longest open stretch."""
    longest = max((s for s in plan if s.decision == "undecided"), key=lambda s: s.length_ft)
    return tuple(s.model_copy(update={"decision": "none"}) if s is longest else s for s in plan)


def join_touching(_: Result, plan: tuple[Stretch, ...]) -> tuple[Stretch, ...]:
    """One run where two of the same kind meet."""
    joined: list[Stretch] = []
    for stretch in plan:
        last = joined[-1] if joined else None
        if last and (last.ring, last.decision, last.fence_type) == (stretch.ring, stretch.decision, stretch.fence_type):
            joined[-1] = last.model_copy(update={"to_ft": stretch.to_ft})
        else:
            joined.append(stretch)
    return tuple(joined)


def back_with(kind: FenceType, least_ft: int) -> Edit:
    """Stronger fence on the long runs."""

    def edit(_: Result, plan: tuple[Stretch, ...]) -> tuple[Stretch, ...]:
        return tuple(
            s.model_copy(update={"fence_type": kind}) if s.decision == "fence" and s.length_ft >= least_ft else s
            for s in plan
        )

    return edit


def stretch_longest(extra_ft: float) -> Edit:
    """Carry the longest run on past its end, to turn it uphill."""

    def edit(_: Result, plan: tuple[Stretch, ...]) -> tuple[Stretch, ...]:
        index = max((i for i, s in enumerate(plan) if s.decision == "fence"), key=lambda i: plan[i].length_ft)
        run, after = plan[index], plan[index + 1] if index + 1 < len(plan) else None
        if after is None or after.ring != run.ring or after.decision == "fence" or after.length_ft < extra_ft + 5:
            return plan
        moved = list(plan)
        moved[index] = run.model_copy(update={"to_ft": round(run.to_ft + extra_ft, 1)})
        moved[index + 1] = after.model_copy(update={"from_ft": round(after.from_ft + extra_ft, 1)})
        return tuple(moved)

    return edit


SITES: tuple[SeedSite, ...] = (
    SeedSite("ga-interstate", "Interstate frontage pad", "Greene County, Georgia", 1),
    SeedSite(
        "sc-wateree",
        "Grain bin yard",
        "Sumter County, South Carolina",
        3,
        TWO,
        edits=((2, ONE, drop_flat),),
    ),
    SeedSite("ga-satilla", "Flatwoods laydown yard", "Ware County, Georgia", 4),
    SeedSite(
        "nc-south-mountains",
        "Ridge tower pad",
        "Burke County, North Carolina",
        20,
        edits=((19, ONE, back_with("wire", 100)), (6, TWO, stretch_longest(24))),
        quotes=(
            Quoted(18, 30, "Test Contractor 1", Extras(outlets=1, gates=1)),
            Quoted(
                5, 30, "Test Contractor 1", Extras(outlets=2, gates=1), "The lower run now turns uphill at its end."
            ),
        ),
    ),
    SeedSite("tn-plateau", "Borrow pit 4", "Marion County, Tennessee", 6, TWO),
    SeedSite(
        "sc-sandhills",
        "Half-moon amphitheater",
        "Chesterfield County, South Carolina",
        9,
        edits=((8, TWO, decide_by_fall), (8, TWO, join_touching)),
    ),
    SeedSite(
        "al-talladega",
        "County road widening",
        "Clay County, Alabama",
        12,
        edits=((11, ONE, back_with("super", 500)),),
        quotes=(Quoted(10, 45, "Test Contractor 2", Extras(outlets=4, gates=2, hard_ground_ft=300)),),
    ),
    SeedSite("fl-blackwater", "Stockpile with pond", "Santa Rosa County, Florida", 7),
    SeedSite(
        "ga-reservoir",
        "Boat ramp parking",
        "Lincoln County, Georgia",
        64,
        TWO,
        edits=((62, TWO, drop_flat), (61, ONE, decide_by_fall), (61, ONE, join_touching)),
        quotes=(Quoted(60, 30, "Test Contractor 3", Extras(outlets=1)),),
    ),
    SeedSite(
        "ga-oconee",
        "River bluff grading",
        "Greene County, Georgia",
        15,
        edits=((14, ONE, decide_by_fall), (14, ONE, join_touching), (14, ONE, back_with("wire", 300))),
        quotes=(Quoted(13, 30, "Test Contractor 4", Extras(outlets=3, gates=1)),),
    ),
    SeedSite(
        "tune-ga-foothills",
        "Spur road landing",
        "Gilmer County, Georgia",
        90,
        quotes=(Quoted(88, 30, "Test Contractor 2", Extras(gates=1, hard_ground_ft=120)),),
    ),
    SeedSite(
        "tune-tn-natchez",
        "Creek crossing staging",
        "Henderson County, Tennessee",
        5,
        TWO,
        edits=((4, TWO, decide_by_fall), (4, TWO, join_touching)),
        quotes=(Quoted(3, 30, "Test Contractor 5", Extras(outlets=2)),),
    ),
    SeedSite("tune-al-conecuh", "Pipeline spread 3", "Escambia County, Alabama", 2, TWO),
    SeedSite("tune-ga-piedmont", "School bus yard", "Jones County, Georgia", 1, TWO, measured=False),
    SeedSite("tune-sc-sumter", "Timber deck 9", "Newberry County, South Carolina", 0, measured=False),
)


def measured(key: str) -> tuple[str, Result]:
    site = _outline(key)
    boundary = check(site.rings_lonlat())
    ground = ground_from_geotiff(site.ground_tiff(), SitePlane.over(boundary.rings))
    measurement = measure(boundary, ground)
    return key, as_result(boundary, measurement, drained_m2(boundary, ground, measurement.stations))


def _outline(key: str) -> RealSite:
    return next(site for site in (*REPORTED, *TUNING) if site.key == key)


def _clip(key: str) -> ElevationClip:
    notes = ground_index()[key]
    surveys = notes["surveys"]
    assert isinstance(surveys, list)
    return ElevationClip(
        tiff=_outline(key).ground_tiff(),
        epsg=int(str(notes["epsg"])),
        fetched_on=str(notes["fetched_on"]),
        surveys=tuple(Survey(**survey) for survey in surveys),
        empty_share=0.0,
    )


def office_time(days_ago: int, hour: int, minute: int, today: datetime | None = None) -> datetime:
    """A moment in office hours that many days back, on the Friday before when the day falls on a weekend."""
    present = (today or now()).astimezone(ZoneInfo(business.TIME_ZONE))
    day = present - timedelta(days=days_ago)
    day -= timedelta(days=max(0, day.weekday() - 4))
    return min(day.replace(hour=hour, minute=minute % 60, second=0, microsecond=0), present - timedelta(minutes=2))


def is_empty(store: Store) -> bool:
    with store.read() as db:
        return db.execute("SELECT 1 FROM price_books LIMIT 1").fetchone() is None


def seed(store: Store, say: Callable[[str], None] = print) -> None:
    """Fill an empty database. Measuring is spread over the processor; storing is one site after the other."""
    say(f"Measuring {sum(site.measured for site in SITES)} seeded sites ...")
    with ProcessPoolExecutor() as pool:
        results = dict(pool.map(measured, [site.clip for site in SITES if site.measured]))
    save_book(store, 0, FIRST_BOOK, ONE, office_time(120, 9, 20))
    for site in reversed(SITES):
        add(store, site, results.get(site.clip))
    say(f"Seeded {len(SITES)} sites.")


def add(store: Store, site: SeedSite, result: Result | None) -> None:
    outline = _outline(site.clip)
    made = office_time(site.days_ago, 8, 7 * site.days_ago)
    site_id = create_site(store, site.name, site.place, outline.lon, outline.lat, site.by, made)
    ground_id = store_ground(store, site_id, _clip(site.clip))
    if site.clip == "tune-sc-sumter":
        return  # nothing but a name and a place yet
    boundary = check(outline.rings_lonlat())
    set_boundary(store, site_id, boundary, f"{site.clip.removeprefix('tune-')}.geojson")
    if result is None:
        return
    measurement_id = store_measurement(
        store, site_id, ground_id, boundary, result, site.by, made + timedelta(minutes=10)
    )
    steps: list[tuple[int, Callable[[], None]]] = []
    for number, (days_ago, person, edit) in enumerate(site.edits):
        steps.append(
            (days_ago * 100 - number, _editing(store, site_id, measurement_id, result, edit, person, days_ago))
        )
    for quoted in site.quotes:
        steps.append((quoted.days_ago * 100 - 50, _quoting(store, site_id, quoted, site.by)))
    for _, step in sorted(steps, key=lambda pair: -pair[0]):
        step()


def _editing(
    store: Store, site_id: int, measurement_id: int, result: Result, edit: Edit, person: str, days_ago: int
) -> Callable[[], None]:
    def step() -> None:
        with store.read() as db:
            plan = latest_plan(db, measurement_id)
        moment = office_time(days_ago, 9 + plan.version, 11 * days_ago)
        save_plan(store, site_id, measurement_id, plan.version, edit(result, plan.stretches), person, moment)

    return step


def _quoting(store: Store, site_id: int, quoted: Quoted, person: str) -> Callable[[], None]:
    def step() -> None:
        with store.read() as db:
            measurement_id = db.execute("SELECT measurement_id FROM sites WHERE id = ?", (site_id,)).fetchone()[0]
            plan = latest_plan(db, measurement_id)
            edition, book, _, _ = latest_book(db)
        asked = QuoteRequest(
            request_id=f"seed-{site_id}-{quoted.days_ago}",
            plan_id=plan.id,
            edition=edition,
            expected_cents=price(plan.stretches, quoted.extras, book).total_cents,
            customer=quoted.customer,
            note=quoted.note,
            valid_days=quoted.valid_days,
            extras=quoted.extras,
        )
        issue_quote(store, site_id, asked, person, office_time(quoted.days_ago, 15, 13 * quoted.days_ago))

    return step
