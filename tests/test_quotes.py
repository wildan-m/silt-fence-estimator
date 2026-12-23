"""Issuing a quote, and what stays true about it afterwards."""

import io
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any

import pytest
from defusedxml import ElementTree
from fastapi.testclient import TestClient
from pypdf import PdfReader

from conftest import Desk
from silt_fence_estimator.desk.pdf import in_acres
from silt_fence_estimator.desk.quotes import today
from silt_fence_estimator.desk.store import Store
from silt_fence_estimator.sources.usgs import CITATION

RIDGE, YARD = 1, 2


def asked(desk: Desk, site_id: int = RIDGE, request_id: str = "request-1", **changes: Any) -> dict[str, Any]:
    extras = changes.pop("extras", {})
    now = desk.client.post(f"/api/sites/{site_id}/price", json={"extras": extras}).json()
    return {
        "request_id": request_id,
        "plan_id": now["plan_id"],
        "edition": now["edition"],
        "expected_cents": now["price"]["total_cents"],
        "customer": "Test Contractor 1",
        "extras": extras,
        **changes,
    }


def issue(desk: Desk, **changes: Any) -> dict[str, Any]:
    answer = desk.client.post(f"/api/sites/{RIDGE}/quotes", json=asked(desk, **changes))
    assert answer.status_code == 201, answer.text
    quote: dict[str, Any] = answer.json()
    return quote


def public(desk: Desk, quote: dict[str, Any]) -> Any:
    """Opened by somebody who never signed in."""
    return TestClient(desk.app).get(f"/api/public/quotes/{quote['link'].removeprefix('/q/')}")


def test_a_quote_carries_the_plan_and_the_price_it_was_issued_with(desk: Desk) -> None:
    plan = desk.site(RIDGE)["plan"]
    quote = issue(desk, extras={"outlets": 2, "gates": 1})
    page = public(desk, quote).json()
    assert page["price"]["fence_ft"] == plan["totals"]["fence_ft"] == quote["fence_ft"]
    assert sum(run["feet"] for run in page["runs"]) == quote["fence_ft"]
    assert sum(line["total_cents"] for line in page["price"]["lines"]) == quote["total_cents"]
    assert desk.site(RIDGE)["state"] == "quoted"


def test_new_prices_plans_measurements_and_outlines_leave_an_issued_quote_alone(desk: Desk) -> None:
    quote = issue(desk)
    before, pdf = public(desk, quote).json(), desk.client.get(f"/api/quotes/{quote['id']}/pdf").content

    prices = desk.client.get("/api/prices").json()
    dearer = {**prices["book"], "standard_per_ft": prices["book"]["standard_per_ft"] * 2}
    saved = desk.client.put("/api/prices", json={"base_edition": prices["edition"], "book": dearer})
    assert saved.json()["edition"] == prices["edition"] + 1
    site = desk.site(RIDGE)
    everywhere = [{**stretch, "decision": "fence", "fence_type": "super"} for stretch in site["plan"]["stretches"]]
    assert desk.save(site, everywhere).status_code == 200
    assert desk.client.post(f"/api/sites/{RIDGE}/measure").status_code == 202
    assert desk.wait(RIDGE)["state"] == "done"
    assert desk.site(RIDGE)["plan"]["version"] == 1  # of the new measurement
    outline = {"type": "Polygon", "coordinates": [[[-81.7, 35.6], [-81.699, 35.6], [-81.699, 35.601], [-81.7, 35.6]]]}
    assert desk.client.put(f"/api/sites/{RIDGE}/boundary", content=json.dumps(outline)).status_code == 200

    assert public(desk, quote).json() == before
    assert desk.client.get(f"/api/quotes/{quote['id']}/pdf").content == pdf


def test_a_later_version_marks_the_older_one_as_replaced(desk: Desk) -> None:
    first = issue(desk)
    second = issue(desk, request_id="request-2", extras={"gates": 1})
    assert (first["number"], second["number"]) == ("TEC-0001-1", "TEC-0001-2")
    assert public(desk, first).json()["replaced"] is True
    assert public(desk, second).json()["replaced"] is False
    assert [quote["version"] for quote in desk.site(RIDGE)["quotes"]] == [2, 1]


def test_the_next_version_can_start_from_what_was_on_the_last_one(desk: Desk) -> None:
    on_it = {"outlets": 3, "gates": 1, "hard_ground_ft": 40}
    issue(desk, extras=on_it, note="Two trips.")
    last = desk.site(RIDGE)["quotes"][0]
    assert (last["extras"], last["note"]) == (on_it, "Two trips.")


def test_the_same_request_sent_many_times_at_once_is_one_quote(desk: Desk) -> None:
    body = asked(desk)
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(lambda _: desk.client.post(f"/api/sites/{RIDGE}/quotes", json=body), range(6)))
    assert {answer.status_code for answer in answers} == {201}
    assert len({answer.json()["id"] for answer in answers}) == 1
    assert len(desk.site(RIDGE)["quotes"]) == 1


def test_undecided_ground_blocks_the_quote(desk: Desk) -> None:
    refused = desk.client.post(f"/api/sites/{YARD}/quotes", json=asked(desk, YARD))
    assert (refused.status_code, refused.json()["code"]) == (409, "undecided")


def test_a_plan_without_fence_cannot_be_quoted(desk: Desk) -> None:
    site = desk.site(RIDGE)
    desk.save(site, [{**stretch, "decision": "none"} for stretch in site["plan"]["stretches"]])
    refused = desk.client.post(f"/api/sites/{RIDGE}/quotes", json=asked(desk))
    assert (refused.status_code, refused.json()["code"]) == (409, "no_fence")


def test_prices_that_moved_under_an_open_quote_are_shown_before_it_goes_out(desk: Desk) -> None:
    body = asked(desk)
    prices = desk.client.get("/api/prices").json()
    cheaper = {**prices["book"], "wire_per_ft": 1}  # not even on this plan, but the list on screen is out of date
    desk.client.put("/api/prices", json={"base_edition": prices["edition"], "book": cheaper})
    refused = desk.client.post(f"/api/sites/{RIDGE}/quotes", json=body)
    assert (refused.status_code, refused.json()["code"]) == (409, "new_prices")


def test_a_plan_that_moved_under_an_open_quote_is_shown_before_it_goes_out(desk: Desk) -> None:
    body, site = asked(desk), desk.site(RIDGE)
    stretches = [{**stretch, "fence_type": "wire"} for stretch in site["plan"]["stretches"]]
    desk.save(site, stretches, desk.someone_else("Estimator 2"))
    refused = desk.client.post(f"/api/sites/{RIDGE}/quotes", json=body)
    assert (refused.status_code, refused.json()["code"]) == (409, "newer_plan")
    assert "Estimator 2" in refused.json()["message"]


def _runs_out_on(desk: Desk, day: date) -> None:
    with Store(desk.folder / "desk.sqlite3").write() as db:
        db.execute("UPDATE quotes SET expires_on = ?", (day.isoformat(),))


def test_the_link_works_until_the_last_day_and_then_says_so(desk: Desk) -> None:
    quote = issue(desk, valid_days=1)
    assert quote["expires_on"] == (today() + timedelta(days=1)).isoformat()
    _runs_out_on(desk, today())
    assert public(desk, quote).status_code == 200
    _runs_out_on(desk, today() - timedelta(days=1))
    gone = public(desk, quote)
    assert gone.status_code == 410
    assert set(gone.json()) == {"code", "message", "number", "phone", "email"}
    pdf = TestClient(desk.app).get(f"/api/public/quotes/{quote['link'].removeprefix('/q/')}/quote.pdf")
    assert pdf.status_code == 410
    assert desk.site(RIDGE)["state"] == "expired"


def test_links_cannot_be_guessed_from_one_another(desk: Desk) -> None:
    links = [issue(desk, request_id=f"request-{n}")["link"].removeprefix("/q/") for n in range(3)]
    assert len(set(links)) == 3
    assert all(len(link) == 43 for link in links)  # 32 random bytes
    assert TestClient(desk.app).get(f"/api/public/quotes/{links[0][:-1]}x").status_code == 404


def test_a_link_leads_to_the_public_address_of_the_desk(open_desk: Callable[..., Desk]) -> None:
    """The office may open the desk under another name than its customers do."""
    desk = open_desk(public_url="https://desk.toeline.test")
    link = issue(desk)["link"]
    assert link.startswith("https://desk.toeline.test/q/")
    assert desk.site(RIDGE)["quotes"][0]["link"] == link
    [line] = [site for site in desk.client.get("/api/sites").json() if site["id"] == RIDGE]
    assert line["last_quote"]["link"] == link


def test_a_link_shows_its_quote_and_nothing_else_about_the_desk(desk: Desk) -> None:
    quote = issue(desk)
    issue(desk, request_id="request-2")
    page = public(desk, quote)
    links = [other["link"].removeprefix("/q/") for other in desk.site(RIDGE)["quotes"]]
    assert not any(link in page.text for link in links)
    for internal in ("confidence", "saved_by", "plan_id", "edition", "issued_by"):
        assert internal not in page.text


def printed(desk: Desk, quote: dict[str, Any]) -> tuple[str, int]:
    """The words of the PDF, and how many sheets it has."""
    reader = PdfReader(io.BytesIO(desk.client.get(f"/api/quotes/{quote['id']}/pdf").content))
    return " ".join(sheet.extract_text() for sheet in reader.pages), len(reader.pages)


def test_a_site_without_a_town_leaves_no_comma_behind(desk: Desk) -> None:
    with Store(desk.folder / "desk.sqlite3").write() as db:
        db.execute("UPDATE sites SET place = '' WHERE id = ?", (RIDGE,))
    words, _ = printed(desk, issue(desk))
    name = desk.site(RIDGE)["name"]
    assert name in words
    assert f"{name}," not in words


def test_the_pdf_says_what_the_page_says(desk: Desk) -> None:
    quote = issue(desk, note="Gate on the north side & <no> work on Sundays", extras={"outlets": 1})
    page = public(desk, quote).json()
    words, sheets = printed(desk, quote)
    assert quote["number"] in words
    assert f"${quote['total_cents'] / 100:,.2f}" in words
    assert "Gate on the north side & <no> work on Sundays" in words
    assert f"1 of {sheets}" in words
    assert CITATION in words
    assert CITATION in page["ground"]
    for run in page["runs"]:
        assert f"{run['feet']:,}" in words


def test_a_little_water_is_not_written_as_none() -> None:
    written = [in_acres(sqft) for sqft in (0, 1, 217, 218, 10_890, 196_020)]
    assert written == ["0.00", "under 0.01", "under 0.01", "0.01", "0.25", "4.50"]


def test_the_drawing_is_sound_and_flags_every_run(desk: Desk) -> None:
    page = public(desk, issue(desk)).json()
    for drawing in (page["drawing_wide"], page["drawing_narrow"]):
        words = [node.text for node in ElementTree.fromstring(drawing).iter() if node.tag.endswith("text")]
        for run in page["runs"]:
            assert run["label"] in words
            assert f"{run['feet']:,}'" in words


def test_the_desk_can_look_at_the_drawing_before_it_goes_out(desk: Desk) -> None:
    answer = desk.client.get(f"/api/sites/{RIDGE}/plan.svg")
    assert answer.headers["content-type"].startswith("image/svg")
    words = [node.text for node in ElementTree.fromstring(answer.text).iter() if node.tag.endswith("text")]
    assert "1" in words
    assert "N" in words


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"customer": "  "}, "customer"),
        ({"valid_days": 0}, "valid_days"),
        ({"extras": {"outlets": -1}}, "extras.outlets"),
        ({"note": "x" * 601}, "note"),
        ({"surprise": 1}, "surprise"),
    ],
)
def test_a_quote_with_wrong_input_is_refused_and_says_which_field(
    desk: Desk, change: dict[str, Any], field: str
) -> None:
    body = {**asked(desk), **change}
    refused = desk.client.post(f"/api/sites/{RIDGE}/quotes", json=body)
    assert refused.status_code == 422
    assert refused.json()["field"] == field


def test_two_people_changing_prices_do_not_overwrite_each_other(desk: Desk) -> None:
    prices = desk.client.get("/api/prices").json()
    other = desk.someone_else("Estimator 2")
    theirs = {"base_edition": prices["edition"], "book": {**prices["book"], "gate_each": 1}}
    mine = {"base_edition": prices["edition"], "book": {**prices["book"], "gate_each": 2}}
    assert other.put("/api/prices", json=theirs).status_code == 200
    refused = desk.client.put("/api/prices", json=mine)
    assert (refused.status_code, refused.json()["code"]) == (409, "newer_prices")
    assert desk.client.get("/api/prices").json()["book"]["gate_each"] == 1


def test_editions_are_only_ever_added(desk: Desk) -> None:
    prices = desk.client.get("/api/prices").json()
    desk.client.put(
        "/api/prices", json={"base_edition": prices["edition"], "book": {**prices["book"], "outlet_each": 1}}
    )
    with Store(desk.folder / "desk.sqlite3").read() as db:
        books = [json.loads(row["book"]) for row in db.execute("SELECT book FROM price_books ORDER BY edition")]
    assert [book["outlet_each"] for book in books] == [prices["book"]["outlet_each"], 1]
