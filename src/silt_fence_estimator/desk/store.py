"""The database: one SQLite file, opened per piece of work, written in short transactions.

Three things are only ever added to, never changed: measurements, versions of a plan and editions of the price
list. An issued quote holds its own copy of everything it says.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    person     TEXT NOT NULL,
    started_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS grounds (
    id         INTEGER PRIMARY KEY,
    tiff       BLOB NOT NULL,
    epsg       INTEGER NOT NULL,
    west REAL NOT NULL, south REAL NOT NULL, east REAL NOT NULL, north REAL NOT NULL,
    fetched_on TEXT NOT NULL,
    surveys    TEXT NOT NULL,
    shade      BLOB NOT NULL,
    terrain    TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS sites (
    id             INTEGER PRIMARY KEY,
    name           TEXT NOT NULL,
    place          TEXT NOT NULL,
    lon            REAL NOT NULL,
    lat            REAL NOT NULL,
    created_at     TEXT NOT NULL,
    created_by     TEXT NOT NULL,
    boundary       TEXT,
    boundary_from  TEXT,
    ground_id      INTEGER REFERENCES grounds (id),
    measurement_id INTEGER REFERENCES measurements (id)
) STRICT;
CREATE TABLE IF NOT EXISTS measurements (
    id        INTEGER PRIMARY KEY,
    site_id   INTEGER NOT NULL REFERENCES sites (id),
    ground_id INTEGER NOT NULL REFERENCES grounds (id),
    boundary  TEXT NOT NULL,
    result    TEXT NOT NULL,
    made_at   TEXT NOT NULL,
    made_by   TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS plans (
    id             INTEGER PRIMARY KEY,
    measurement_id INTEGER NOT NULL REFERENCES measurements (id),
    version        INTEGER NOT NULL,
    stretches      TEXT NOT NULL,
    changes        TEXT NOT NULL,
    saved_at       TEXT NOT NULL,
    saved_by       TEXT NOT NULL,
    UNIQUE (measurement_id, version)
) STRICT;
CREATE TABLE IF NOT EXISTS price_books (
    edition  INTEGER PRIMARY KEY,
    book     TEXT NOT NULL,
    saved_at TEXT NOT NULL,
    saved_by TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS quotes (
    id          INTEGER PRIMARY KEY,
    site_id     INTEGER NOT NULL REFERENCES sites (id),
    version     INTEGER NOT NULL,
    plan_id     INTEGER NOT NULL REFERENCES plans (id),
    request_id  TEXT NOT NULL UNIQUE,
    token       TEXT NOT NULL UNIQUE,
    issued_at   TEXT NOT NULL,
    issued_by   TEXT NOT NULL,
    expires_on  TEXT NOT NULL,
    fence_ft    INTEGER NOT NULL,
    total_cents INTEGER NOT NULL,
    snapshot    TEXT NOT NULL,
    pdf         BLOB NOT NULL,
    UNIQUE (site_id, version)
) STRICT;
CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY,
    site_id     INTEGER NOT NULL REFERENCES sites (id),
    kind        TEXT NOT NULL,
    state       TEXT NOT NULL,
    step        TEXT NOT NULL,
    share       REAL NOT NULL,
    problem     TEXT,
    started_at  TEXT NOT NULL,
    started_by  TEXT NOT NULL,
    finished_at TEXT
) STRICT;
CREATE UNIQUE INDEX IF NOT EXISTS one_job_per_site ON jobs (site_id) WHERE state = 'running';
CREATE INDEX IF NOT EXISTS quotes_of_site ON quotes (site_id, version);
"""


def now() -> datetime:
    return datetime.now(UTC)


def stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._open() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            yield db
        finally:
            db.close()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """One consistent view of the database, however long the reading takes."""
        with self._open() as db:
            db.execute("BEGIN")
            yield db

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """All or nothing. The lock is taken at once, so what is checked inside stays true until it is stored."""
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")


def new_id(cursor: sqlite3.Cursor) -> int:
    assert cursor.lastrowid is not None
    return cursor.lastrowid
