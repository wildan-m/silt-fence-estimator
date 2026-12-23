"""The desk over HTTP. The office signs in; a person with a quote link sees that quote and nothing else."""

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Any

import httpx2
from fastapi import APIRouter, Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi import Path as PathPart
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from silt_fence_estimator.accuracy.disturb import LEVELS
from silt_fence_estimator.desk import business
from silt_fence_estimator.desk.drawing import draw_plan, to_svg
from silt_fence_estimator.desk.ground import GroundLibrary
from silt_fence_estimator.desk.jobs import Bench, Job, last_job
from silt_fence_estimator.desk.plan import FenceType, PlanError, Stretch, Totals
from silt_fence_estimator.desk.pricing import FENCE_NAMES, Extras, Price, PriceBook, PriceError, price
from silt_fence_estimator.desk.quotes import (
    LinkExpired,
    PublicQuote,
    QuoteRequest,
    QuoteSummary,
    issue_quote,
    latest_book,
    public_pdf,
    public_quote,
    quotes_of,
    save_book,
    surveyed,
    today,
)
from silt_fence_estimator.desk.result import Result
from silt_fence_estimator.desk.settings import Settings
from silt_fence_estimator.desk.sites import (
    Conflict,
    NotFound,
    SavedPlan,
    State,
    create_site,
    latest_plan,
    measurement_of,
    plan_versions,
    save_plan,
    set_boundary,
    site_row,
    state_of,
)
from silt_fence_estimator.desk.store import Store, now, stamp
from silt_fence_estimator.desk.words import ONE_LINE, PRINTABLE
from silt_fence_estimator.method.boundary import LARGEST_FILE_BYTES, BoundaryError, read_boundary
from silt_fence_estimator.sources import CensusGeocoder, DiskCache, SourceError, UsgsElevation
from silt_fence_estimator.sources.http import USER_AGENT
from silt_fence_estimator.sources.usgs import COVERAGE, CREDIT

COOKIE = "desk"
SESSION_DAYS = 14
LARGEST_BODY = LARGEST_FILE_BYTES + 100_000
FIGURES = Path(__file__).parent.parent / "data" / "accuracy.json"
WEB = Path(__file__).parent.parent.parent.parent / "web" / "dist"
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; "
        "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Opener-Policy": "same-origin",
}


class Desk:
    """Everything a request needs, made once when the server starts."""

    def __init__(self, settings: Settings, client: httpx2.Client | None = None) -> None:
        self.settings = settings
        self.store = Store(settings.data_dir / "desk.sqlite3")
        self.client = client or httpx2.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True)
        cache = settings.data_dir / "cache"
        online = settings.allow_network
        self.library = GroundLibrary(UsgsElevation(self.client, DiskCache(cache / "usgs")) if online else None)
        addresses = DiskCache(cache / "census", max_age_days=30)
        self.geocoder = CensusGeocoder(self.client, addresses) if online else None
        self.bench = Bench(self.store, self.library)
        self.wrong_passwords: list[float] = []

    def close(self) -> None:
        self.bench.close()
        self.client.close()


# ---- what comes in


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SignIn(Body):
    password: str = Field(min_length=1, max_length=200)
    person: Annotated[str, Field(min_length=1, max_length=60), ONE_LINE]


class NewSite(Body):
    name: Annotated[str, Field(min_length=1, max_length=80), ONE_LINE, PRINTABLE]
    place: Annotated[str, Field(max_length=120), ONE_LINE, PRINTABLE] = ""
    lon: float = Field(ge=COVERAGE[0], le=COVERAGE[2], allow_inf_nan=False)
    lat: float = Field(ge=COVERAGE[1], le=COVERAGE[3], allow_inf_nan=False)


class Where(Body):
    text: Annotated[str, Field(min_length=1, max_length=200), ONE_LINE]


class GroundWanted(Body):
    span_ft: float = Field(default=1_000, ge=300, le=4_000, allow_inf_nan=False)


class PlanToSave(Body):
    measurement_id: int
    base_version: int
    stretches: tuple[Stretch, ...] = Field(max_length=2_000)


class PriceWanted(Body):
    extras: Extras = Extras()


class BookToSave(Body):
    base_edition: int
    book: PriceBook


# ---- what goes out


class Match(BaseModel):
    label: str
    lon: float
    lat: float


class SiteLine(BaseModel):
    id: int
    name: str
    place: str
    state: State
    fence_ft: int | None
    undecided_ft: int | None
    acres: float | None
    outline_ft: int | None
    last_quote: QuoteSummary | None
    touched_at: str
    touched_by: str


class GroundFacts(BaseModel):
    id: int
    credit: str
    surveyed: str
    fetched_on: str
    terrain: dict[str, Any]


class SiteDetail(BaseModel):
    id: int
    name: str
    place: str
    lon: float
    lat: float
    state: State
    boundary: dict[str, Any] | None
    boundary_from: str | None
    ground: GroundFacts | None
    job: Job | None
    measurement_id: int | None
    measured_at: str | None
    measured_by: str | None
    result: Result | None
    plan: SavedPlan | None
    history: list[SavedPlan]
    quotes: list[QuoteSummary]


class Prices(BaseModel):
    edition: int
    book: PriceBook
    saved_at: str
    saved_by: str
    fence_names: dict[FenceType, str]


def desk_of(request: Request) -> Desk:
    desk: Desk = request.app.state.desk
    return desk


DeskHere = Annotated[Desk, Depends(desk_of)]


def signed_in(desk: DeskHere, desk_cookie: Annotated[str | None, Cookie(alias=COOKIE)] = None) -> str:
    """The name of the person at the desk, or a refusal."""
    if desk_cookie:
        with desk.store.read() as db:
            row = db.execute(
                "SELECT person FROM sessions WHERE token_hash = ? AND expires_at > ?",
                (_hash(desk_cookie), stamp(now())),
            ).fetchone()
        if row:
            return str(row["person"])
    raise HTTPException(401, {"code": "sign_in", "message": "Sign in first."})


Person = Annotated[str, Depends(signed_in)]
SiteId = Annotated[int, PathPart(ge=1, le=2**53)]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@contextmanager
def _reading(desk: Desk) -> Iterator[sqlite3.Connection]:
    with desk.store.read() as db:
        yield db


open_routes = APIRouter(prefix="/api")
office = APIRouter(prefix="/api", dependencies=[Depends(signed_in)])


# ---- signing in


@open_routes.post("/session")
def sign_in(body: SignIn, response: Response, desk: DeskHere) -> dict[str, str]:
    recent = [moment for moment in desk.wrong_passwords if moment > time.monotonic() - 60]
    if len(recent) >= 10:
        raise HTTPException(429, {"code": "slow_down", "message": "Too many wrong passwords. Wait a minute."})
    if not hmac.compare_digest(body.password.encode(), desk.settings.office_password.encode()):
        desk.wrong_passwords = [*recent, time.monotonic()]
        raise HTTPException(401, {"code": "wrong_password", "message": "That is not the office password."})
    token = secrets.token_urlsafe(32)
    with desk.store.write() as db:
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (stamp(now()),))
        db.execute(
            "INSERT INTO sessions (token_hash, person, started_at, expires_at) VALUES (?, ?, ?, ?)",
            (_hash(token), body.person, stamp(now()), stamp(now() + timedelta(days=SESSION_DAYS))),
        )
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_DAYS * 86_400,
        httponly=True,
        samesite="lax",
        secure=desk.settings.secure_cookies,
        path="/",
    )
    return {"person": body.person}


@office.get("/session")
def who_am_i(person: Person) -> dict[str, str]:
    return {"person": person}


@open_routes.delete("/session", status_code=204)
def sign_out(
    response: Response, desk: DeskHere, desk_cookie: Annotated[str | None, Cookie(alias=COOKIE)] = None
) -> None:
    if desk_cookie:
        with desk.store.write() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash(desk_cookie),))
    response.delete_cookie(COOKIE, path="/")


# ---- sites


@office.get("/sites")
def list_sites(desk: DeskHere) -> list[SiteLine]:
    lines = []
    day = today()
    with _reading(desk) as db:
        for site in db.execute("SELECT * FROM sites").fetchall():
            plan = result = None
            touched = (site["created_at"], site["created_by"])
            if site["measurement_id"] is not None:
                _, result = measurement_of(db, site)
                plan = latest_plan(db, site["measurement_id"])
                touched = (plan.saved_at, plan.saved_by)
            quotes = quotes_of(db, site["id"], day, desk.settings.public_url)
            if quotes and quotes[0].issued_at > touched[0]:
                touched = (quotes[0].issued_at, quotes[0].issued_by)
            lines.append(
                SiteLine(
                    id=site["id"],
                    name=site["name"],
                    place=site["place"],
                    state=state_of(db, site, day),
                    fence_ft=plan.totals.fence_ft if plan else None,
                    undecided_ft=plan.totals.undecided_ft if plan else None,
                    acres=result.acres if result else None,
                    outline_ft=round(result.outline_ft) if result else None,
                    last_quote=quotes[0] if quotes else None,
                    touched_at=touched[0],
                    touched_by=touched[1],
                )
            )
    return sorted(lines, key=lambda line: line.touched_at, reverse=True)


@office.post("/sites", status_code=201)
def add_site(body: NewSite, person: Person, desk: DeskHere) -> dict[str, int]:
    return {"id": create_site(desk.store, body.name, body.place, body.lon, body.lat, person)}


@office.get("/sites/{site_id}")
def show_site(site_id: SiteId, desk: DeskHere) -> SiteDetail:
    with _reading(desk) as db:
        site = site_row(db, site_id)
        result = plan = measured = None
        history: list[SavedPlan] = []
        ground_id = site["ground_id"]
        if site["measurement_id"] is not None:
            measured, result = measurement_of(db, site)
            history = plan_versions(db, site["measurement_id"])
            plan, ground_id = history[0], measured["ground_id"]
        ground = db.execute(
            "SELECT id, terrain, surveys, fetched_on FROM grounds WHERE id = ?", (ground_id,)
        ).fetchone()
        return SiteDetail(
            id=site["id"],
            name=site["name"],
            place=site["place"],
            lon=site["lon"],
            lat=site["lat"],
            state=state_of(db, site, today()),
            boundary=json.loads(site["boundary"]) if site["boundary"] else None,
            boundary_from=site["boundary_from"],
            ground=GroundFacts(
                id=ground["id"],
                credit=CREDIT,
                surveyed=surveyed(json.loads(ground["surveys"])),
                fetched_on=ground["fetched_on"],
                terrain=json.loads(ground["terrain"]),
            )
            if ground
            else None,
            job=last_job(db, site_id),
            measurement_id=site["measurement_id"],
            measured_at=measured["made_at"] if measured else None,
            measured_by=measured["made_by"] if measured else None,
            result=result,
            plan=plan,
            history=history,
            quotes=quotes_of(db, site_id, today(), desk.settings.public_url),
        )


@office.get("/sites/{site_id}/job")
def show_job(site_id: SiteId, desk: DeskHere) -> Job | None:
    with _reading(desk) as db:
        site_row(db, site_id)
        return last_job(db, site_id)


@office.get("/grounds/{ground_id}/shade.png")
def shade(ground_id: SiteId, desk: DeskHere) -> Response:
    with _reading(desk) as db:
        row = db.execute("SELECT shade FROM grounds WHERE id = ?", (ground_id,)).fetchone()
    if row is None:
        raise NotFound("There is no such ground.")
    return Response(bytes(row["shade"]), media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


@office.get("/sites/{site_id}/thumbnail.svg")
def thumbnail(site_id: SiteId, desk: DeskHere) -> Response:
    """The outline and its runs, small enough for a list."""
    return _drawn(desk, site_id, 96, 64, detailed=False)


@office.get("/sites/{site_id}/plan.svg")
def plan_drawing(site_id: SiteId, desk: DeskHere) -> Response:
    """The saved plan the way a quote prints it."""
    return _drawn(desk, site_id, 660, 300, detailed=True)


def _drawn(desk: Desk, site_id: int, width: float, height: float, *, detailed: bool) -> Response:
    with _reading(desk) as db:
        site = site_row(db, site_id)
        measurement, result = measurement_of(db, site)
        plan = latest_plan(db, site["measurement_id"])
        ground = db.execute("SELECT terrain FROM grounds WHERE id = ?", (measurement["ground_id"],)).fetchone()
    terrain = json.loads(ground["terrain"]) if detailed else None
    gathers = result.gathers if detailed else []
    drawing = draw_plan(result.rings, plan.stretches, gathers, terrain, width, height, text=12)
    return Response(
        to_svg(drawing, f"Site plan of {site['name']}"),
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, no-cache"},
    )


COORDINATES = re.compile(r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


@office.post("/places")
def find_place(body: Where, desk: DeskHere) -> list[Match]:
    """Coordinates are read here and go nowhere. An address goes to the Census geocoder."""
    pair = COORDINATES.match(body.text)
    if pair:
        lat, lon = float(pair[1]), float(pair[2])
        west, south, east, north = COVERAGE
        if west <= lat <= east and south <= lon <= north:
            lat, lon = lon, lat  # typed the other way round, which is plain from the numbers
        if not (west <= lon <= east and south <= lat <= north):
            message = f"{body.text} is outside the lower 48 states. Write latitude, then longitude: 33.72, -83.28."
            raise HTTPException(422, {"code": "outside", "message": message})
        return [Match(label=f"{lat:.5f}, {lon:.5f}", lon=lon, lat=lat)]
    if desk.geocoder is None:
        message = "This desk is set to work without the network. Type coordinates instead of an address."
        raise HTTPException(503, {"code": "unavailable", "message": message, "can_retry": False})
    return [Match(label=match.address, lon=match.lon, lat=match.lat) for match in desk.geocoder.find(body.text)]


@office.post("/sites/{site_id}/ground", status_code=202)
def get_ground(site_id: SiteId, body: GroundWanted, person: Person, desk: DeskHere) -> dict[str, bool]:
    desk.bench.fetch_ground(site_id, body.span_ft * 0.3048, person)
    return {"started": True}


@office.put("/sites/{site_id}/boundary")
async def put_boundary(
    site_id: SiteId, request: Request, desk: DeskHere, came_from: Annotated[str, ONE_LINE] = "drawn"
) -> dict[str, float]:
    """The body is the file itself, GeoJSON or KML, or the outline drawn on the map as GeoJSON."""
    content = await request.body()
    boundary = await run_in_threadpool(read_boundary, content)
    await run_in_threadpool(set_boundary, desk.store, site_id, boundary, came_from[:80])
    return {"acres": round(boundary.acres, 2)}


@office.post("/sites/{site_id}/measure", status_code=202)
def start_measuring(site_id: SiteId, person: Person, desk: DeskHere) -> dict[str, bool]:
    desk.bench.measure(site_id, person)
    return {"started": True}


@office.put("/sites/{site_id}/plan")
def put_plan(site_id: SiteId, body: PlanToSave, person: Person, desk: DeskHere) -> SavedPlan:
    return save_plan(desk.store, site_id, body.measurement_id, body.base_version, body.stretches, person)


# ---- prices and quotes


class PriceNow(BaseModel):
    edition: int
    plan_id: int
    totals: Totals
    price: Price


@office.post("/sites/{site_id}/price")
def price_now(site_id: SiteId, body: PriceWanted, desk: DeskHere) -> PriceNow:
    with _reading(desk) as db:
        site = site_row(db, site_id)
        measurement_of(db, site)
        plan = latest_plan(db, site["measurement_id"])
        edition, book, _, _ = latest_book(db)
    priced = price(plan.stretches, body.extras, book)
    return PriceNow(edition=edition, plan_id=plan.id, totals=plan.totals, price=priced)


@office.post("/sites/{site_id}/quotes", status_code=201)
def add_quote(site_id: SiteId, body: QuoteRequest, person: Person, desk: DeskHere) -> QuoteSummary:
    quote_id = issue_quote(desk.store, site_id, body, person)
    with _reading(desk) as db:
        owner = db.execute("SELECT site_id FROM quotes WHERE id = ?", (quote_id,)).fetchone()["site_id"]
        issued = quotes_of(db, owner, today(), desk.settings.public_url)
        return next(quote for quote in issued if quote.id == quote_id)


@office.get("/quotes/{quote_id}/pdf")
def office_pdf(quote_id: SiteId, desk: DeskHere) -> Response:
    with _reading(desk) as db:
        row = db.execute("SELECT pdf, snapshot FROM quotes WHERE id = ?", (quote_id,)).fetchone()
    if row is None:
        raise NotFound("There is no such quote.")
    return _pdf(json.loads(row["snapshot"])["number"], bytes(row["pdf"]))


@office.get("/prices")
def show_prices(desk: DeskHere) -> Prices:
    with _reading(desk) as db:
        edition, book, saved_at, saved_by = latest_book(db)
    return Prices(
        edition=edition,
        book=book,
        saved_at=saved_at,
        saved_by=saved_by,
        fence_names=dict(FENCE_NAMES),
    )


@office.put("/prices")
def put_prices(body: BookToSave, person: Person, desk: DeskHere) -> Prices:
    save_book(desk.store, body.base_edition, body.book, person)
    return show_prices(desk)


@office.get("/accuracy")
def accuracy() -> dict[str, Any]:
    figures: dict[str, Any] = json.loads(FIGURES.read_text(encoding="ascii"))
    return {**figures, "levels": LEVELS}


# ---- the public side


Token = Annotated[str, PathPart(min_length=20, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]


@open_routes.get("/public/quotes/{token}")
def read_public_quote(token: Token, desk: DeskHere) -> PublicQuote:
    with _reading(desk) as db:
        return public_quote(db, token, today())


@open_routes.get("/public/quotes/{token}/quote.pdf")
def read_public_pdf(token: Token, desk: DeskHere) -> Response:
    with _reading(desk) as db:
        return _pdf(*public_pdf(db, token, today()))


def _pdf(number: str, content: bytes) -> Response:
    headers = {"Content-Disposition": f'inline; filename="{number}.pdf"', "Cache-Control": "private, no-store"}
    return Response(content, media_type="application/pdf", headers=headers)


# ---- the app


def create_app(settings: Settings, client: httpx2.Client | None = None, web: Path = WEB) -> FastAPI:
    desk = Desk(settings, client)

    @asynccontextmanager
    async def running(_: FastAPI) -> AsyncIterator[None]:
        yield
        await run_in_threadpool(desk.close)

    app = FastAPI(
        title=business.NAME,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=running,
    )
    app.state.desk = desk
    app.add_middleware(GZipMiddleware, minimum_size=1_000)
    app.add_middleware(Guard, public_url=settings.public_url)
    app.include_router(open_routes)
    app.include_router(office)
    _add_refusals(app)
    _add_pages(app, web)
    return app


def _in_words(field: str, fault: dict[str, Any]) -> str:
    """What is wrong with one value that came in, for the person who typed it."""
    name = f"The {field.rpartition('.')[2].replace('_', ' ')}"
    limits = fault.get("ctx", {})
    match fault["type"]:
        case "missing" | "string_too_short":
            return f"{name} is empty."
        case "string_too_long":
            return f"{name} is too long. It can have {limits['max_length']} characters."
        case "greater_than_equal":
            return f"{name} has to be at least {limits['ge']:,}."
        case "less_than_equal":
            return f"{name} can be {limits['le']:,} at most."
        case "not_printable":
            return f"{name} has a character that the PDF cannot print: {limits['one']}"
        case _:
            return f"{name} cannot be read: {fault['msg'].lower()}."


def _add_refusals(app: FastAPI) -> None:
    """Every refusal has the same shape: a code for the page, a sentence for the person."""

    def answer(status: int, code: str, message: str, **more: Any) -> JSONResponse:
        return JSONResponse({"code": code, "message": message, **more}, status)

    @app.exception_handler(StarletteHTTPException)  # the parent of FastAPI's own, so that both come here
    async def refused(_: Request, fault: StarletteHTTPException) -> JSONResponse:
        detail: Any = fault.detail
        if not isinstance(detail, dict):
            detail = {"code": "refused", "message": str(detail)}
        return JSONResponse(detail, fault.status_code)

    @app.exception_handler(RequestValidationError)
    async def malformed(_: Request, fault: RequestValidationError) -> JSONResponse:
        first = fault.errors()[0]
        field = ".".join(str(part) for part in first["loc"][1:]) or "request"
        return answer(422, "invalid", _in_words(field, first), field=field)

    @app.exception_handler(NotFound)
    async def missing(_: Request, fault: NotFound) -> JSONResponse:
        return answer(404, "not_found", str(fault.args[0]))

    @app.exception_handler(LinkExpired)
    async def expired(_: Request, fault: LinkExpired) -> JSONResponse:
        return answer(
            410,
            "expired",
            f"Quote {fault.number} was valid until {datetime.fromisoformat(fault.expires_on):%B %-d, %Y}.",
            number=fault.number,
            phone=business.PHONE,
            email=business.EMAIL,
        )

    @app.exception_handler(Conflict)
    async def conflict(_: Request, fault: Conflict) -> JSONResponse:
        return answer(409, fault.code, fault.message, **fault.detail)

    @app.exception_handler(BoundaryError)
    async def bad_outline(_: Request, fault: BoundaryError) -> JSONResponse:
        return answer(422, fault.code, fault.message, at=fault.at)

    @app.exception_handler(PlanError)
    async def bad_plan(_: Request, fault: PlanError) -> JSONResponse:
        return answer(422, "plan", str(fault))

    @app.exception_handler(PriceError)
    async def bad_price(_: Request, fault: PriceError) -> JSONResponse:
        return answer(422, "price", str(fault))

    @app.exception_handler(SourceError)
    async def source(_: Request, fault: SourceError) -> JSONResponse:
        status = {"no_match": 404, "outside": 422, "busy": 503, "timeout": 504}.get(fault.problem, 502)
        return answer(status, fault.problem, fault.message, can_retry=fault.can_retry)


class Guard:
    """Refuses changes sent from another website and bodies that are too big, and puts the security headers on answers.

    Plain ASGI: a browser that goes away in the middle of a request is nobody's fault and leaves no trace.
    """

    def __init__(self, app: ASGIApp, public_url: str = "") -> None:
        self.app = app
        self.public_host = public_url.partition("://")[2]  # a proxy may put its own name in the Host header

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        origin = request.headers.get("origin")
        app = self.app
        if (
            request.method not in ("GET", "HEAD", "OPTIONS")
            and origin
            and origin.partition("://")[2] not in {request.headers.get("host"), self.public_host} - {""}
        ):
            app = JSONResponse({"code": "origin", "message": "That request came from another website."}, 403)

        received = 0

        async def receive_counted() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > LARGEST_BODY:
                raise HTTPException(
                    413, {"code": "too_big_file", "message": "The file is over 2 MB. An outline is a few kilobytes."}
                )
            return message

        async def send_guarded(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
                if request.url.path.startswith("/api/"):
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        await app(scope, receive_counted, send_guarded)


def _add_pages(app: FastAPI, web: Path) -> None:
    """The built front end. Every address that is not a file or an API path gets the one page."""

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            raise NotFound("There is nothing at this address.")
        file = web / path
        # In this order: to an impossible name is_file says no, and resolve raises.
        if path and file.is_file() and file.resolve().is_relative_to(web.resolve()):
            lasting = path.startswith("assets/")
            age = "public, max-age=31536000, immutable" if lasting else "no-cache"
            return FileResponse(file, headers={"Cache-Control": age})
        index = web / "index.html"
        if not index.is_file():
            return Response("The front end has not been built yet. Run: uv run silt-fence serve", 503)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
