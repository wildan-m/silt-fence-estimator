"""What people type or paste, on its way to a list, a drawing and a PDF."""

import io
from typing import Any

import pytest
from defusedxml import ElementTree
from pypdf import PdfReader

from conftest import Desk
from silt_fence_estimator.desk.drawing import Drawing, to_svg
from silt_fence_estimator.desk.pdf import cannot_print
from silt_fence_estimator.desk.words import one_line, some_lines
from test_quotes import RIDGE, asked, issue, public

HERE = {"lon": -83.28, "lat": 33.72}


@pytest.mark.parametrize(
    ("pasted", "kept"),
    [
        ("  Creek\tpad   2 ", "Creek pad 2"),
        ("Creek\x0bpad\x002", "Creek pad 2"),  # a word processor breaks lines with 0x0b
        ("\u202eCreek\u200b pad\ufeff", "Creek pad"),  # direction marks, spaces without a width
        ("Nguye\u0302\u0303n pad", "Nguy\u1ec5n pad"),  # accents that came as characters of their own
        ('Pad & <b>yard</b> "2"\'', 'Pad & <b>yard</b> "2"\''),
    ],
)
def test_a_pasted_name_becomes_one_clean_line(desk: Desk, pasted: str, kept: str) -> None:
    made = desk.client.post("/api/sites", json={"name": pasted, "place": pasted, **HERE})
    site = desk.site(made.json()["id"])
    assert (site["name"], site["place"]) == (kept, kept)


def test_the_name_of_an_uploaded_file_is_cleaned_too(desk: Desk) -> None:
    corners = [[-83.2807, 33.7193], [-83.2793, 33.7193], [-83.2793, 33.7207], [-83.2807, 33.7193]]
    site_id = desk.client.post("/api/sites", json={"name": "Pad", **HERE}).json()["id"]
    desk.client.put(
        f"/api/sites/{site_id}/boundary",
        params={"came_from": "Cafe\u0301\x0b pad.geojson"},  # macOS hands over the accent as a character of its own
        json={"type": "Polygon", "coordinates": [corners]},
    )
    assert desk.site(site_id)["boundary_from"] == "Caf\u00e9 pad.geojson"


def test_a_name_that_nobody_can_see_is_an_empty_one(desk: Desk) -> None:
    refused = desk.client.post("/api/sites", json={"name": "\u200b\x00\n", **HERE})
    assert (refused.status_code, refused.json()["message"]) == (422, "The name is empty.")


def test_a_note_keeps_its_lines() -> None:
    assert some_lines("Gate  on the north side.\r\n\r\nCall\x07 first. ") == "Gate on the north side.\n\nCall first."


def test_every_character_that_is_let_in_can_be_drawn() -> None:
    known = "".join(one for one in map(chr, range(0x110000)) if not cannot_print(one_line(one)))
    title = one_line(known)
    assert len(title) > 500
    assert ElementTree.fromstring(to_svg(Drawing(10, 10, ()), title)).get("aria-label") == title


def test_the_pdf_prints_every_letter_of_a_name(desk: Desk) -> None:
    names = {
        "customer": "Nguy\u1ec5n Test \u0141\u00f3d\u017a",
        "note": "Ca\u00f1\u00f3n \u0218 pad, \u201cgate 2\u201d",
    }
    quote = issue(desk, **names)
    words = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf_of(desk, quote))).pages)
    for name in names.values():
        assert name in words
    assert public(desk, quote).json()["customer"] == names["customer"]


def pdf_of(desk: Desk, quote: dict[str, Any]) -> bytes:
    return desk.client.get(f"/api/quotes/{quote['id']}/pdf").content


@pytest.mark.parametrize("field", ["customer", "note"])
def test_what_the_pdf_cannot_print_is_refused_before_it_goes_out(desk: Desk, field: str) -> None:
    body = {**asked(desk), field: "Test \u5de5\u5730"}
    refused = desk.client.post(f"/api/sites/{RIDGE}/quotes", json=body)
    assert refused.status_code == 422
    assert refused.json()["message"] == f"The {field} has a character that the PDF cannot print: \u5de5"
    assert desk.site(RIDGE)["quotes"] == []
    unnamed = desk.client.post("/api/sites", json={"name": "Pad \U0001f600", **HERE})
    assert unnamed.json()["message"].endswith("cannot print: \U0001f600")
