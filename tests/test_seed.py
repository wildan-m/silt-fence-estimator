"""The seeded sites, on a clean database: every state is there, and no network was needed."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from silt_fence_estimator.cli import main
from silt_fence_estimator.desk.api import create_app
from silt_fence_estimator.desk.seed import SITES, is_empty, seed
from silt_fence_estimator.desk.settings import SEEDED_PASSWORD, Settings, load_env_file
from silt_fence_estimator.desk.store import Store


def test_a_clean_database_is_filled_with_sites_in_every_state(tmp_path: Path) -> None:
    store = Store(tmp_path / "desk.sqlite3")
    assert is_empty(store)
    seed(store, say=lambda _: None)
    assert not is_empty(store)
    with TestClient(create_app(Settings(data_dir=tmp_path, allow_network=False))) as client:
        client.post("/api/session", json={"password": SEEDED_PASSWORD, "person": "Estimator 1"})
        sites = client.get("/api/sites").json()
        assert len(sites) == len(SITES)
        assert {site["state"] for site in sites} == {"new", "undecided", "edited", "quoted", "expired"}
        assert sum(bool(site["undecided_ft"]) for site in sites) >= 4
        for site in sites:
            shown = client.get(f"/api/sites/{site['id']}").json()
            assert shown["ground"]["terrain"]["contours"], site["name"]
            for quote in shown["quotes"]:
                page = client.get(f"/api/public/quotes/{quote['link'].removeprefix('/q/')}")
                assert page.status_code == (410 if quote["expired"] else 200)


def test_seeding_twice_is_refused_unless_told_to_start_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SILT_FENCE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("silt_fence_estimator.cli.seed", seed_prices_only)
    assert main(["seed"]) == 0
    assert main(["seed"]) == 1
    assert "already filled" in capsys.readouterr().out
    assert main(["seed", "--reset"]) == 0


def seed_prices_only(store: Store) -> None:
    with store.write() as db:
        db.execute("INSERT INTO price_books VALUES (1, '{}', '2026-01-01T00:00:00+00:00', 'Estimator 1')")


def test_settings_come_from_the_environment_and_the_file_never_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SILT_FENCE_PORT", "9001")
    monkeypatch.delenv("SILT_FENCE_OFFLINE", raising=False)
    monkeypatch.delenv("SILT_FENCE_PUBLIC_URL", raising=False)
    file = tmp_path / ".env"
    file.write_text("# a comment\nSILT_FENCE_PORT=9002\nSILT_FENCE_OFFLINE='1'\nnot a setting\n", encoding="utf-8")
    load_env_file(file)
    settings = Settings.read()
    assert (settings.port, settings.allow_network, settings.secure_cookies) == (9001, False, False)
    assert Settings.read({"SILT_FENCE_PUBLIC_URL": "https://quotes.toeline.test/"}).secure_cookies
