"""Quotes. Issuing one takes a copy of everything it says: outline, runs, prices, drawing, PDF.

After that the site can be edited and the price list changed, and the quote stays as it was sent.
"""

import json
import secrets
import sqlite3
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from silt_fence_estimator.desk import business
from silt_fence_estimator.desk.drawing import draw_plan, to_svg
from silt_fence_estimator.desk.pdf import quote_pdf
from silt_fence_estimator.desk.plan import FenceType, Stretch, station
from silt_fence_estimator.desk.pricing import FENCE_NAMES, Extras, Price, PriceBook, price
from silt_fence_estimator.desk.result import Gather, Result, Ring, drains_to
from silt_fence_estimator.desk.sites import Conflict, NotFound, latest_plan, measurement_of, site_row
from silt_fence_estimator.desk.store import Store, new_id, now, stamp
from silt_fence_estimator.desk.words import ONE_LINE, PRINTABLE, SOME_LINES
from silt_fence_estimator.sources.usgs import CITATION

LINK_BYTES = 32


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    request_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    plan_id: int
    edition: int
    expected_cents: int
    customer: Annotated[str, Field(min_length=1, max_length=120), ONE_LINE, PRINTABLE]
    note: Annotated[str, Field(max_length=600), SOME_LINES, PRINTABLE] = ""
    valid_days: int = Field(default=30, ge=1, le=180)
    extras: Extras = Extras()


class QuotedRun(BaseModel):
    label: str
    ring: int
    start: str
    end: str
    feet: int
    fence_type: FenceType
    fence_name: str
    drains_sqft: int


class Snapshot(BaseModel):
    """What a quote says, for good."""

    number: str
    version: int
    site_name: str
    place: str
    customer: str
    note: str
    issued_by: str
    issued_on: str
    expires_on: str
    acres: float
    outline_ft: float
    rings: list[Ring]
    stretches: list[Stretch]
    gathers: list[Gather]
    terrain: dict[str, Any]
    runs: list[QuotedRun]
    extras: Extras
    price: Price
    edition: int
    book: PriceBook
    ground_credit: str
    surveyed: str

    @property
    def ground(self) -> str:
        """Where the heights under the plan come from, and what they cannot know."""
        return (
            f"Ground: 1 m bare-earth elevation, {self.surveyed}. {self.ground_credit} "
            "Grading done after the survey is not in it."
        )


class QuoteSummary(BaseModel):
    id: int
    number: str
    version: int
    customer: str
    note: str
    extras: Extras
    fence_ft: int
    total_cents: int
    issued_at: str
    issued_by: str
    expires_on: str
    expired: bool
    replaced: bool
    link: str


def today() -> date:
    return datetime.now(ZoneInfo(business.TIME_ZONE)).date()


# ---- price list


def latest_book(db: sqlite3.Connection) -> tuple[int, PriceBook, str, str]:
    row = db.execute("SELECT * FROM price_books ORDER BY edition DESC LIMIT 1").fetchone()
    if row is None:
        raise NotFound("There is no price list yet.")
    return row["edition"], PriceBook.model_validate_json(row["book"]), row["saved_at"], row["saved_by"]


def save_book(store: Store, base_edition: int, book: PriceBook, person: str, moment: datetime | None = None) -> int:
    with store.write() as db:
        row = db.execute("SELECT edition, book, saved_by FROM price_books ORDER BY edition DESC LIMIT 1").fetchone()
        current = row["edition"] if row else 0
        if row and PriceBook.model_validate_json(row["book"]) == book:
            return int(current)
        if current != base_edition:
            raise Conflict(
                "newer_prices",
                f"{row['saved_by']} saved new prices while you were editing. Yours have not been stored.",
            )
        db.execute(
            "INSERT INTO price_books (edition, book, saved_at, saved_by) VALUES (?, ?, ?, ?)",
            (current + 1, book.model_dump_json(), stamp(moment or now()), person),
        )
        return int(current) + 1


# ---- quoting


def numbered_runs(stretches: Sequence[Stretch], result: Result) -> list[QuotedRun]:
    """Runs in the order a crew walks them: clockwise, the outline first."""
    runs = [stretch for stretch in stretches if stretch.decision == "fence"]
    return [
        QuotedRun(
            label=str(number),
            ring=run.ring,
            start=station(run.from_ft),
            end=station(run.to_ft % result.rings[run.ring].length_ft),
            feet=run.listed_ft,
            fence_type=run.fence_type,
            fence_name=FENCE_NAMES[run.fence_type],
            drains_sqft=drains_to(run, result.drains),
        )
        for number, run in enumerate(runs, start=1)
    ]


def issue_quote(store: Store, site_id: int, asked: QuoteRequest, person: str, on: datetime | None = None) -> int:
    """Everything is checked and stored under one lock. The same request sent twice gives the same quote."""
    moment = on or now()
    with store.write() as db:
        twin = db.execute("SELECT id, site_id FROM quotes WHERE request_id = ?", (asked.request_id,)).fetchone()
        if twin:
            return int(twin["id"])
        site = site_row(db, site_id)
        measurement, result = measurement_of(db, site)
        plan = latest_plan(db, measurement["id"])
        if plan.id != asked.plan_id:
            raise Conflict(
                "newer_plan", f"{plan.saved_by} saved another version of this plan. Look at it before quoting."
            )
        if plan.totals.undecided_stretches:
            raise Conflict("undecided", "Some stretches are still undecided. Decide them on the plan, then quote.")
        if not plan.totals.runs:
            raise Conflict("no_fence", "There is no fence on this plan, so there is nothing to quote.")
        edition, book, _, _ = latest_book(db)
        priced = price(plan.stretches, asked.extras, book)
        if edition != asked.edition or priced.total_cents != asked.expected_cents:
            raise Conflict(
                "new_prices", "The prices changed while this quote was open. Check the new total, then issue it."
            )

        version = (
            1 + db.execute("SELECT COALESCE(MAX(version), 0) FROM quotes WHERE site_id = ?", (site_id,)).fetchone()[0]
        )
        ground = db.execute("SELECT terrain, surveys FROM grounds WHERE id = ?", (measurement["ground_id"],)).fetchone()
        issued_on = moment.astimezone(ZoneInfo(business.TIME_ZONE)).date()
        snapshot = Snapshot(
            number=f"{business.QUOTE_PREFIX}-{site_id:04d}-{version}",
            version=version,
            site_name=site["name"],
            place=site["place"],
            customer=asked.customer,
            note=asked.note,
            issued_by=person,
            issued_on=issued_on.isoformat(),
            expires_on=(issued_on + timedelta(days=asked.valid_days)).isoformat(),
            acres=result.acres,
            outline_ft=result.outline_ft,
            rings=result.rings,
            stretches=list(plan.stretches),
            gathers=result.gathers,
            terrain=json.loads(ground["terrain"]),
            runs=numbered_runs(plan.stretches, result),
            extras=asked.extras,
            price=priced,
            edition=edition,
            book=book,
            ground_credit=CITATION,
            surveyed=surveyed(json.loads(ground["surveys"])),
        )
        return new_id(
            db.execute(
                "INSERT INTO quotes (site_id, version, plan_id, request_id, token, issued_at, issued_by, expires_on,"
                " fence_ft, total_cents, snapshot, pdf) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    site_id,
                    version,
                    plan.id,
                    asked.request_id,
                    secrets.token_urlsafe(LINK_BYTES),
                    stamp(moment),
                    person,
                    snapshot.expires_on,
                    priced.fence_ft,
                    priced.total_cents,
                    snapshot.model_dump_json(),
                    quote_pdf(snapshot),
                ),
            )
        )


def surveyed(surveys: list[list[str]]) -> str:
    years = sorted({day[:4] for survey in surveys for day in survey[1:] if day})
    if not years:
        return "survey date not known"
    return f"surveyed {years[0]}" if len(years) == 1 else f"surveyed {years[0]} to {years[-1]}"


def quotes_of(db: sqlite3.Connection, site_id: int, on: date, public_url: str = "") -> list[QuoteSummary]:
    """Every version, the newest first."""
    rows = db.execute(
        "SELECT id, version, token, issued_at, issued_by, expires_on, fence_ft, total_cents, snapshot"
        " FROM quotes WHERE site_id = ? ORDER BY version DESC",
        (site_id,),
    ).fetchall()
    summaries = []
    for place, row in enumerate(rows):
        snapshot = json.loads(row["snapshot"])
        summaries.append(
            QuoteSummary(
                id=row["id"],
                number=snapshot["number"],
                version=row["version"],
                customer=snapshot["customer"],
                note=snapshot["note"],
                extras=snapshot["extras"],
                fence_ft=row["fence_ft"],
                total_cents=row["total_cents"],
                issued_at=row["issued_at"],
                issued_by=row["issued_by"],
                expires_on=row["expires_on"],
                expired=row["expires_on"] < on.isoformat(),
                replaced=place > 0,
                link=f"{public_url}/q/{row['token']}",
            )
        )
    return summaries


class PublicQuote(BaseModel):
    """What a person with the link gets to see, and nothing else about the desk."""

    business: dict[str, str]
    number: str
    version: int
    replaced: bool
    site_name: str
    place: str
    customer: str
    note: str
    issued_on: str
    expires_on: str
    acres: float
    outline_ft: int
    runs: list[QuotedRun]
    gathers: int
    price: Price
    drawing_wide: str
    drawing_narrow: str
    ground: str


class LinkExpired(LookupError):
    """The link was right once. `number` helps the office find the quote."""

    def __init__(self, number: str, expires_on: str) -> None:
        super().__init__(number)
        self.number = number
        self.expires_on = expires_on


def _by_token(db: sqlite3.Connection, token: str, on: date) -> sqlite3.Row:
    row: sqlite3.Row | None = db.execute("SELECT * FROM quotes WHERE token = ?", (token,)).fetchone()
    if row is None:
        raise NotFound("This link does not lead to a quote.")
    if row["expires_on"] < on.isoformat():
        raise LinkExpired(json.loads(row["snapshot"])["number"], row["expires_on"])
    return row


def public_quote(db: sqlite3.Connection, token: str, on: date) -> PublicQuote:
    row = _by_token(db, token, on)
    snapshot = Snapshot.model_validate_json(row["snapshot"])
    newest = db.execute("SELECT MAX(version) FROM quotes WHERE site_id = ?", (row["site_id"],)).fetchone()[0]
    return PublicQuote(
        business={"name": business.NAME, "trade": business.TRADE, "phone": business.PHONE, "email": business.EMAIL},
        number=snapshot.number,
        version=snapshot.version,
        replaced=snapshot.version < newest,
        site_name=snapshot.site_name,
        place=snapshot.place,
        customer=snapshot.customer,
        note=snapshot.note,
        issued_on=snapshot.issued_on,
        expires_on=snapshot.expires_on,
        acres=snapshot.acres,
        outline_ft=round(snapshot.outline_ft),
        runs=snapshot.runs,
        gathers=len(snapshot.gathers),
        price=snapshot.price,
        drawing_wide=_drawing(snapshot, 900, 520, 14),
        drawing_narrow=_drawing(snapshot, 360, 400, 13),
        ground=snapshot.ground,
    )


def public_pdf(db: sqlite3.Connection, token: str, on: date) -> tuple[str, bytes]:
    row = _by_token(db, token, on)
    return json.loads(row["snapshot"])["number"], bytes(row["pdf"])


def _drawing(snapshot: Snapshot, width: float, height: float, text: float) -> str:
    plan = draw_plan(snapshot.rings, snapshot.stretches, snapshot.gathers, snapshot.terrain, width, height, text=text)
    return to_svg(plan, f"Site plan of {snapshot.site_name} with the fence runs in orange")
