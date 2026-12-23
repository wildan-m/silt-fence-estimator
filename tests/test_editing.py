"""Saving a plan: every version is kept, and two people at one site never overwrite each other."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from conftest import Desk

RIDGE, YARD = 1, 2


def decided(stretches: list[dict[str, Any]], decision: str) -> list[dict[str, Any]]:
    return [{**s, "decision": decision} if s["decision"] == "undecided" else s for s in stretches]


def test_a_saved_plan_becomes_the_next_version_with_a_name_on_it(desk: Desk) -> None:
    site = desk.site(YARD)
    open_ft = site["plan"]["totals"]["undecided_ft"]
    assert open_ft > 0
    saved = desk.save(site, decided(site["plan"]["stretches"], "fence")).json()
    assert (saved["version"], saved["saved_by"]) == (2, "Estimator 1")
    assert saved["totals"]["undecided_ft"] == 0
    assert saved["totals"]["fence_ft"] == site["plan"]["totals"]["fence_ft"] + open_ft
    assert {(change["before"], change["after"]) for change in saved["changes"]} == {("undecided", "fence")}


def test_the_measured_result_stays_beside_the_edited_one(desk: Desk) -> None:
    before = desk.site(YARD)
    desk.save(before, decided(before["plan"]["stretches"], "none"))
    after = desk.site(YARD)
    assert after["state"] == "edited"
    assert after["result"] == before["result"]
    assert [plan["version"] for plan in after["history"]] == [2, 1]
    assert after["history"][1]["stretches"] == before["plan"]["stretches"]


def test_the_second_of_two_people_is_told_and_nothing_is_overwritten(desk: Desk) -> None:
    site = desk.site(YARD)
    other = desk.someone_else("Estimator 2")
    assert desk.save(site, decided(site["plan"]["stretches"], "fence"), other).status_code == 200
    refused = desk.save(site, decided(site["plan"]["stretches"], "none"))
    assert refused.status_code == 409
    assert refused.json()["code"] == "newer_plan"
    assert refused.json()["saved_by"] == "Estimator 2"
    assert "Yours is still on your screen" in refused.json()["message"]
    now = desk.site(YARD)
    assert (now["plan"]["version"], now["plan"]["saved_by"]) == (2, "Estimator 2")


def test_many_saves_at_the_same_moment_leave_one_new_version(desk: Desk) -> None:
    site = desk.site(YARD)
    plans = [decided(site["plan"]["stretches"], "fence"), decided(site["plan"]["stretches"], "none")]
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda n: desk.save(site, plans[n % 2]).status_code, range(8)))
    assert set(answers) == {200, 409}
    assert desk.site(YARD)["plan"]["version"] == 2


def test_the_same_save_sent_twice_is_one_version(desk: Desk) -> None:
    site = desk.site(YARD)
    plan = decided(site["plan"]["stretches"], "fence")
    first, second = desk.save(site, plan), desk.save(site, plan)
    assert first.json() == second.json()


def test_saving_without_a_change_makes_no_version(desk: Desk) -> None:
    site = desk.site(YARD)
    assert desk.save(site, site["plan"]["stretches"]).json()["version"] == 1


def test_a_plan_for_an_older_measurement_is_refused(desk: Desk) -> None:
    site = desk.site(RIDGE)
    desk.client.post(f"/api/sites/{RIDGE}/measure")
    assert desk.wait(RIDGE)["state"] == "done"
    refused = desk.save(site, decided(site["plan"]["stretches"], "fence"))
    assert (refused.status_code, refused.json()["code"]) == (409, "measured_again")


def test_a_plan_with_a_gap_in_it_never_reaches_the_database(desk: Desk) -> None:
    site = desk.site(YARD)
    refused = desk.save(site, site["plan"]["stretches"][1:])
    assert (refused.status_code, refused.json()["code"]) == (422, "plan")
    assert "a gap at" in refused.json()["message"]
    assert desk.site(YARD)["plan"]["version"] == 1
