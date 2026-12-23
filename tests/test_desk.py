"""The desk from the outside: who gets in, a site from address to measurement, and what happens when things fail."""

import asyncio
import json
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from conftest import PASSWORD, Desk
from silt_fence_estimator.accuracy.real import REPORTED
from silt_fence_estimator.desk import business
from silt_fence_estimator.desk.api import create_app
from silt_fence_estimator.desk.jobs import STEPS
from silt_fence_estimator.desk.settings import Settings
from silt_fence_estimator.desk.store import Store
from test_sources import ground, matched

RIDGE, YARD = 1, 2
OCONEE = next(site for site in REPORTED if site.key == "ga-oconee")
Open = Callable[..., Desk]


def new_site(desk: Desk, lon: float = OCONEE.lon, lat: float = OCONEE.lat) -> int:
    body = {"name": "Test pad", "place": "", "lon": lon, "lat": lat}
    return int(desk.client.post("/api/sites", json=body).json()["id"])


def square(lon: float, lat: float, half: float = 0.0006) -> str:
    west, south, east, north = lon - half, lat - half, lon + half, lat + half
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return json.dumps({"type": "Polygon", "coordinates": [ring]})


# ---- signing in


OFFICE_ONLY = [
    ("GET", "/api/sites"),
    ("POST", "/api/sites"),
    ("GET", "/api/sites/1"),
    ("GET", "/api/sites/1/job"),
    ("GET", "/api/sites/1/thumbnail.svg"),
    ("GET", "/api/sites/1/plan.svg"),
    ("PUT", "/api/sites/1/boundary"),
    ("POST", "/api/sites/1/ground"),
    ("POST", "/api/sites/1/measure"),
    ("PUT", "/api/sites/1/plan"),
    ("POST", "/api/sites/1/price"),
    ("POST", "/api/sites/1/quotes"),
    ("GET", "/api/quotes/1/pdf"),
    ("GET", "/api/grounds/1/shade.png"),
    ("GET", "/api/prices"),
    ("PUT", "/api/prices"),
    ("POST", "/api/places"),
    ("GET", "/api/accuracy"),
    ("GET", "/api/session"),
]


def test_nothing_but_a_quote_link_opens_without_signing_in(desk: Desk) -> None:
    stranger = TestClient(desk.app)
    for method, path in OFFICE_ONLY:
        answer = stranger.request(method, path)
        assert (answer.status_code, answer.json()["code"]) == (401, "sign_in"), path
    every = {(method.upper(), path) for path, methods in desk.app.openapi()["paths"].items() for method in methods}
    open_to_all = {
        ("POST", "/api/session"),
        ("DELETE", "/api/session"),
        ("GET", "/api/public/quotes/{token}"),
        ("GET", "/api/public/quotes/{token}/quote.pdf"),
    }
    assert open_to_all < every
    assert len(every - open_to_all) == len(OFFICE_ONLY)  # a new route has to be added to the list above


def test_the_cookie_is_out_of_reach_of_scripts_and_the_token_is_not_in_the_database(open_desk: Open) -> None:
    desk = open_desk(secure_cookies=True)
    answer = TestClient(desk.app).post("/api/session", json={"password": PASSWORD, "person": "Estimator 1"})
    cookie = answer.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" in cookie
    token = cookie.split(";")[0].split("=", 1)[1]
    assert token.encode() not in b"".join(path.read_bytes() for path in desk.folder.glob("desk.sqlite3*"))


def test_signing_out_ends_the_session_everywhere(desk: Desk) -> None:
    token = desk.client.cookies["desk"]
    assert desk.client.delete("/api/session").status_code == 204
    kept = TestClient(desk.app, cookies={"desk": token})
    assert kept.get("/api/sites").status_code == 401


def test_an_old_session_has_to_sign_in_again(desk: Desk) -> None:
    with Store(desk.folder / "desk.sqlite3").write() as db:
        db.execute("UPDATE sessions SET expires_at = '2020-01-01T00:00:00+00:00'")
    assert desk.client.get("/api/sites").status_code == 401


def test_guessing_the_password_is_slowed_down(desk: Desk) -> None:
    stranger = TestClient(desk.app)
    answers = [stranger.post("/api/session", json={"password": f"{n}", "person": "x"}).status_code for n in range(12)]
    assert answers == [401] * 10 + [429] * 2


def test_a_change_sent_from_another_website_is_refused(desk: Desk) -> None:
    body = {"name": "Test pad", "place": "", "lon": OCONEE.lon, "lat": OCONEE.lat}
    refused = desk.client.post("/api/sites", json=body, headers={"Origin": "https://elsewhere.test"})
    assert (refused.status_code, refused.json()["code"]) == (403, "origin")
    allowed = desk.client.post("/api/sites", json=body, headers={"Origin": "http://testserver"})
    assert allowed.status_code == 201


def test_a_proxy_that_renames_the_host_does_not_lock_the_office_out(open_desk: Callable[..., Desk]) -> None:
    desk = open_desk(public_url="https://desk.toeline.test")
    body = {"name": "Test pad", "place": "", "lon": OCONEE.lon, "lat": OCONEE.lat}
    answers = {
        "https://desk.toeline.test": 201,
        "https://elsewhere.test": 403,
        "https://[": 403,
        "null": 403,
    }
    for origin, status in answers.items():
        sent = desk.client.post("/api/sites", json=body, headers={"Origin": origin, "Host": "127.0.0.1:8150"})
        assert sent.status_code == status, origin


def test_every_answer_carries_the_security_headers(desk: Desk) -> None:
    for path in ("/api/sites", "/api/nothing", "/"):
        headers = desk.client.get(path).headers
        assert "default-src 'self'" in headers["content-security-policy"]
        assert headers["referrer-policy"] == "no-referrer"


def test_a_file_that_is_too_big_is_refused_whether_or_not_it_says_its_length(desk: Desk) -> None:
    half = b" " * 1_100_000
    for content in (half + half, iter([half, half])):
        refused = desk.client.put(f"/api/sites/{RIDGE}/boundary", content=content)
        assert (refused.status_code, refused.json()["code"]) == (413, "too_big_file")
        assert "default-src 'self'" in refused.headers["content-security-policy"]


@pytest.mark.parametrize(
    ("method", "path", "body", "words"),
    [
        ("POST", "/api/places", {"text": "   "}, "The text is empty."),
        ("POST", "/api/sites", {"name": "x" * 81, "lon": -83, "lat": 33}, "The name is too long. It can have 80 "),
        ("POST", "/api/sites", {"name": "x", "lon": -83, "lat": 12}, "The lat has to be at least 24"),
        ("POST", "/api/sites/2/price", {"extras": {"outlets": 201}}, "The outlets can be 200 at most."),
        ("POST", "/api/sites/2/price", {"extras": {"outlets": "two"}}, "The outlets cannot be read: input should"),
        ("POST", "/api/sites/2/price", {"extras": {"flags": 1}}, "The flags cannot be read: extra inputs"),
    ],
)
def test_a_value_that_does_not_fit_is_refused_in_words(
    desk: Desk, method: str, path: str, body: dict[str, Any], words: str
) -> None:
    refused = desk.client.request(method, path, json=body)
    assert (refused.status_code, refused.json()["code"]) == (422, "invalid")
    assert refused.json()["message"].startswith(words)


def test_an_address_or_method_that_does_not_exist_is_refused_like_everything_else(desk: Desk) -> None:
    for method, path in (("GET", "/api/nothing"), ("POST", "/api/nothing"), ("DELETE", "/api/sites/1")):
        refused = desk.client.request(method, path)
        assert refused.status_code in (404, 405)
        assert set(refused.json()) >= {"code", "message"}


def test_an_address_that_is_no_file_of_the_front_end_gets_the_one_page(tmp_path: Path) -> None:
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("the one page")
    (web / "assets" / "app.js").write_text("a script")
    (tmp_path / "beside.txt").write_text("not for the public")
    client = TestClient(create_app(Settings(data_dir=tmp_path, office_password=PASSWORD), web=web))
    assert client.get("/assets/app.js").text == "a script"
    for odd in ("/", "/sites/3", "/%00", "/assets/%00.js", "/..%2fbeside.txt", "/assets", f"/{'a' * 5_000}"):
        answer = client.get(odd)
        assert (answer.status_code, answer.text) == (200, "the one page"), odd


def test_a_browser_that_leaves_while_a_page_is_on_its_way_is_not_a_server_error(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<!doctype html>")
    app = create_app(Settings(data_dir=tmp_path, office_password=PASSWORD), web=tmp_path)
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": [(b"host", b"testserver")],
        "server": ("testserver", 80),
        "client": ("192.0.2.1", 1),
    }

    async def receive() -> dict[str, Any]:
        return {"type": "http.disconnect"}

    async def send(_: Any) -> None:
        return

    asyncio.run(app(scope, receive, send))


# ---- a new site


def test_coordinates_are_read_here_and_go_to_nobody(desk: Desk) -> None:
    for text in ("33.72, -83.28", "33.72 -83.28", " -83.28 , 33.72 "):
        [found] = desk.client.post("/api/places", json={"text": text}).json()
        assert (found["lat"], found["lon"]) == (33.72, -83.28)
    refused = desk.client.post("/api/places", json={"text": "51.5, -0.12"})
    assert (refused.status_code, refused.json()["code"]) == (422, "outside")


def test_an_address_is_looked_up(open_desk: Open) -> None:
    desk = open_desk(lambda _: matched("100 TEST RD, TESTVILLE, GA, 30000"))
    [found] = desk.client.post("/api/places", json={"text": "100 Test Rd, Testville GA"}).json()
    assert found == {"label": "100 TEST RD, TESTVILLE, GA, 30000", "lon": -83.28, "lat": 33.72}


@pytest.mark.parametrize(
    ("answer", "status", "code"),
    [(httpx2.Response(429), 503, "busy"), (matched(), 404, "no_match"), (httpx2.Response(403), 502, "bad_answer")],
)
def test_a_geocoder_that_cannot_help_says_why(open_desk: Open, answer: httpx2.Response, status: int, code: str) -> None:
    refused = open_desk(lambda _: answer).client.post("/api/places", json={"text": "100 Test Rd"})
    assert (refused.status_code, refused.json()["code"]) == (status, code)
    assert refused.json()["message"]


def test_from_coordinates_to_a_measured_site_without_the_network(desk: Desk) -> None:
    site_id = new_site(desk)
    assert desk.site(site_id)["state"] == "new"
    assert desk.client.post(f"/api/sites/{site_id}/ground", json={}).status_code == 202
    assert desk.wait(site_id)["state"] == "done"
    assert desk.site(site_id)["ground"]["terrain"]["contours"]
    outline = square(OCONEE.lon, OCONEE.lat)
    assert desk.client.put(f"/api/sites/{site_id}/boundary", content=outline).json()["acres"] > 1
    assert desk.client.post(f"/api/sites/{site_id}/measure").status_code == 202
    assert desk.wait(site_id)["state"] == "done"
    site = desk.site(site_id)
    totals = site["plan"]["totals"]
    assert site["state"] in ("measured", "undecided")
    assert abs(totals["fence_ft"] + totals["undecided_ft"] + totals["none_ft"] - site["result"]["outline_ft"]) < 10
    assert desk.client.get(f"/api/grounds/{site['ground']['id']}/shade.png").content.startswith(b"\x89PNG")


def test_ground_that_is_not_on_file_is_fetched_from_usgs(open_desk: Open) -> None:
    asked: list[str] = []

    def service(request: httpx2.Request) -> httpx2.Response:
        asked.append(request.url.path.rsplit("/", 1)[-1])
        return ground(request)

    desk = open_desk(service)
    site_id = new_site(desk, -84.5, 34.5)
    desk.client.put(f"/api/sites/{site_id}/boundary", content=square(-84.5, 34.5))
    desk.client.post(f"/api/sites/{site_id}/measure")
    assert desk.wait(site_id)["state"] == "done"
    assert asked == ["exportImage", "query"]
    site = desk.site(site_id)
    assert site["ground"]["surveyed"] == "surveyed 2019"
    # The stub's ground is dead level, so there is nothing to tell and the tool must say so.
    assert site["state"] == "undecided"
    assert site["plan"]["totals"]["fence_ft"] == 0
    assert {finding["why"] for finding in site["result"]["findings"]} == {"flat"}


def test_a_failed_measurement_says_why_and_can_be_started_again(open_desk: Open) -> None:
    answers = [httpx2.Response(429)]
    desk = open_desk(lambda request: answers[0] if answers else ground(request))
    site_id = new_site(desk, -84.5, 34.5)
    desk.client.put(f"/api/sites/{site_id}/boundary", content=square(-84.5, 34.5))
    desk.client.post(f"/api/sites/{site_id}/measure")
    job = desk.wait(site_id)
    assert job["state"] == "failed"
    assert job["problem"]["code"] == "busy"
    assert job["problem"]["can_retry"] is True
    assert desk.site(site_id)["state"] == "failed"
    answers.clear()
    desk.client.post(f"/api/sites/{site_id}/measure")
    assert desk.wait(site_id)["state"] == "done"


def test_without_the_network_the_desk_says_so_and_keeps_working(open_desk: Open) -> None:
    desk = open_desk(allow_network=False)
    site_id = new_site(desk, -84.5, 34.5)
    desk.client.post(f"/api/sites/{site_id}/ground", json={})
    assert "without the network" in desk.wait(site_id)["problem"]["message"]
    refused = desk.client.post("/api/places", json={"text": "100 Test Rd"})
    assert (refused.status_code, refused.json()["code"]) == (503, "unavailable")
    assert desk.client.post(f"/api/sites/{YARD}/measure").status_code == 202
    assert desk.wait(YARD)["state"] == "done"


def test_measuring_is_started_once_however_often_it_is_pressed(open_desk: Open) -> None:
    go = threading.Event()

    def slow(request: httpx2.Request) -> httpx2.Response:
        go.wait(10)
        return ground(request)

    desk = open_desk(slow)
    site_id = new_site(desk, -84.5, 34.5)
    desk.client.put(f"/api/sites/{site_id}/boundary", content=square(-84.5, 34.5))
    answers = [desk.client.post(f"/api/sites/{site_id}/measure") for _ in range(3)]
    assert [answer.status_code for answer in answers] == [202, 409, 409]
    assert desk.site(site_id)["state"] == "measuring"
    moved = desk.client.put(f"/api/sites/{site_id}/boundary", content=square(-84.5, 34.5))
    assert (moved.status_code, moved.json()["code"]) == (409, "measuring")
    go.set()
    assert desk.wait(site_id)["state"] == "done"


def test_a_job_cut_off_by_a_restart_is_shown_as_failed(desk: Desk) -> None:
    with Store(desk.folder / "desk.sqlite3").write() as db:
        db.execute(
            "INSERT INTO jobs (site_id, kind, state, step, share, started_at, started_by)"
            " VALUES (?, 'measure', 'running', ?, 0.3, '2026-01-01T00:00:00+00:00', 'Estimator 1')",
            (YARD, STEPS["ground"][0]),
        )
    again = create_app(Settings(data_dir=desk.folder, office_password=PASSWORD))
    with TestClient(again) as client:
        client.post("/api/session", json={"password": PASSWORD, "person": "Estimator 1"})
        job = client.get(f"/api/sites/{YARD}/job").json()
        assert (job["state"], job["problem"]["code"]) == ("failed", "stopped")
        assert client.post(f"/api/sites/{YARD}/measure").status_code == 202


def test_an_outline_that_crosses_itself_is_refused_with_the_place(desk: Desk) -> None:
    ring = [[-83.281, 33.719], [-83.279, 33.721], [-83.279, 33.719], [-83.281, 33.721], [-83.281, 33.719]]
    outline = json.dumps({"type": "Polygon", "coordinates": [ring]})
    refused = desk.client.put(f"/api/sites/{RIDGE}/boundary", content=outline)
    assert refused.status_code == 422
    assert refused.json()["at"] == pytest.approx([-83.28, 33.72], abs=1e-6)
    assert desk.site(RIDGE)["measurement_id"] is not None  # the outline on file is still the old one


def test_a_file_far_too_large_is_turned_away_before_it_is_read(desk: Desk) -> None:
    refused = desk.client.put(f"/api/sites/{RIDGE}/boundary", content=b" " * 2_300_000)
    assert refused.status_code == 413


def test_measuring_without_an_outline_is_refused(desk: Desk) -> None:
    site_id = new_site(desk)
    refused = desk.client.post(f"/api/sites/{site_id}/measure")
    assert (refused.status_code, refused.json()["message"]) == (404, "This site has no outline yet.")


def test_what_is_not_there_is_not_found(desk: Desk) -> None:
    for path in ("/api/sites/999", "/api/sites/999/job", "/api/grounds/999/shade.png", "/api/quotes/999/pdf"):
        assert desk.client.get(path).status_code == 404, path
    assert desk.client.get("/api/public/quotes/" + "x" * 43).status_code == 404


@pytest.mark.parametrize(
    "change", [{"name": " "}, {"lon": 12.5}, {"lat": None}, {"name": "x" * 81}, {"lon": "NaN"}, {"surprise": 1}]
)
def test_a_site_with_wrong_input_is_not_made(desk: Desk, change: dict[str, Any]) -> None:
    body = {"name": "Test pad", "place": "", "lon": OCONEE.lon, "lat": OCONEE.lat, **change}
    assert desk.client.post("/api/sites", json=body).status_code == 422
    assert len(desk.client.get("/api/sites").json()) == 2


def test_the_screens_name_the_same_firm_and_time_zone_as_the_server() -> None:
    screens = (Path(__file__).parent.parent / "web/src/desk/business.ts").read_text(encoding="utf-8")
    assert f"NAME = '{business.NAME}'" in screens
    assert f"TIME_ZONE = '{business.TIME_ZONE}'" in screens
