"""A desk with two measured sites on it, made once and handed to every test as its own copy. Nothing here goes out
to the network: a client without a stub refuses every request."""

import shutil
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from silt_fence_estimator.desk.api import create_app
from silt_fence_estimator.desk.pricing import FIRST_BOOK
from silt_fence_estimator.desk.quotes import save_book
from silt_fence_estimator.desk.seed import SeedSite, add, measured
from silt_fence_estimator.desk.settings import Settings
from silt_fence_estimator.desk.store import Store

PASSWORD = "a-test-password"
Answer = Callable[[httpx2.Request], httpx2.Response]


def refuse(request: httpx2.Request) -> httpx2.Response:
    raise AssertionError(f"a test went out to the network: {request.url}")


@dataclass
class Desk:
    """A running desk, and one person signed in at it."""

    app: FastAPI
    client: TestClient
    folder: Path

    def someone_else(self, person: str = "Estimator 2") -> TestClient:
        other = TestClient(self.app)
        assert other.post("/api/session", json={"password": PASSWORD, "person": person}).status_code == 200
        return other

    def wait(self, site_id: int) -> dict[str, Any]:
        for _ in range(600):
            job: dict[str, Any] = self.client.get(f"/api/sites/{site_id}/job").json()
            if job["state"] != "running":
                return job
            time.sleep(0.02)
        raise AssertionError("the job never came to an end")

    def site(self, site_id: int) -> dict[str, Any]:
        found: dict[str, Any] = self.client.get(f"/api/sites/{site_id}").json()
        return found

    def save(self, site: dict[str, Any], stretches: list[dict[str, Any]], client: TestClient | None = None) -> Any:
        body = {
            "measurement_id": site["measurement_id"],
            "base_version": site["plan"]["version"],
            "stretches": stretches,
        }
        return (client or self.client).put(f"/api/sites/{site['id']}/plan", json=body)


@pytest.fixture(scope="session")
def filled(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Site 1 has every stretch decided, site 2 has undecided ones. Both are really measured."""
    folder = tmp_path_factory.mktemp("filled")
    store = Store(folder / "desk.sqlite3")
    save_book(store, 0, FIRST_BOOK, "Estimator 1")
    for clip, name in (("nc-south-mountains", "Test ridge"), ("sc-wateree", "Test yard")):
        add(store, SeedSite(clip, name, "Test County", 5), measured(clip)[1])
    return folder


@pytest.fixture
def open_desk(filled: Path, tmp_path: Path) -> Iterator[Callable[..., Desk]]:
    """Start a desk on a copy of the filled database. Pass a function to answer its requests to the outside."""
    running: list[TestClient] = []

    def start(answer: Answer = refuse, **changes: Any) -> Desk:
        folder = tmp_path / f"desk-{len(running)}"
        shutil.copytree(filled, folder)
        settings = Settings(data_dir=folder, office_password=PASSWORD, **changes)
        app = create_app(settings, httpx2.Client(transport=httpx2.MockTransport(answer)))
        client = TestClient(app)
        client.__enter__()
        running.append(client)
        assert client.post("/api/session", json={"password": PASSWORD, "person": "Estimator 1"}).status_code == 200
        return Desk(app, client, folder)

    yield start
    for client in running:
        client.__exit__(None, None, None)


@pytest.fixture
def desk(open_desk: Callable[..., Desk]) -> Desk:
    return open_desk()
