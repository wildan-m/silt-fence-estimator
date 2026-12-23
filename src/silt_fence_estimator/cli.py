"""The `silt-fence` command.

uv run silt-fence serve     build the front end if it is stale, seed an empty database, serve the desk
uv run silt-fence seed      only the database; with --reset it is thrown away and made again
"""

import argparse
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import uvicorn

from silt_fence_estimator.desk.api import WEB, create_app
from silt_fence_estimator.desk.seed import is_empty, seed
from silt_fence_estimator.desk.settings import SEEDED_PASSWORD, Settings, SettingsError, load_env_file
from silt_fence_estimator.desk.store import Store


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="silt-fence", description="The estimating desk for silt fence.")
    commands = parser.add_subparsers(dest="command", required=True)
    serve_command = commands.add_parser("serve", help="build what is stale, seed an empty database, serve the desk")
    serve_command.add_argument("--port", type=int, help="8150 unless set here or in .env")
    seed_command = commands.add_parser("seed", help="fill the database with fictional sites")
    seed_command.add_argument("--reset", action="store_true", help="throw the present database away first")
    options = parser.parse_args(arguments)

    load_env_file(Path(".env"))
    try:
        settings = Settings.read()
    except SettingsError as fault:
        print(fault)
        return 1
    if options.command == "seed":
        return _seed(settings, reset=options.reset)
    return _serve(settings, options.port or settings.port)


def _seed(settings: Settings, *, reset: bool) -> int:
    database = settings.data_dir / "desk.sqlite3"
    if reset:
        for ending in ("", "-wal", "-shm"):
            database.with_name(database.name + ending).unlink(missing_ok=True)
    store = Store(database)
    if not is_empty(store):
        print(f"{database} is already filled. Use --reset to throw it away and start again.")
        return 1
    seed(store)
    return 0


def _serve(settings: Settings, port: int) -> int:
    if _stale(WEB) and not _build(WEB.parent):
        return 1
    store = Store(settings.data_dir / "desk.sqlite3")
    if is_empty(store):
        seed(store)
    if settings.office_password == SEEDED_PASSWORD:
        print(f"Office password: {SEEDED_PASSWORD} (seeded, set SILT_FENCE_OFFICE_PASSWORD to change it)")
    print(f"The desk is at http://localhost:{port}", flush=True)
    uvicorn.run(create_app(settings), host=settings.host, port=port, log_level="warning")
    return 0


def _stale(built: Path) -> bool:
    page = built / "index.html"
    if not page.is_file():
        return True
    made = page.stat().st_mtime
    folder = built.parent
    sources = [
        folder / "index.html",
        folder / "package-lock.json",
        *folder.glob("src/**/*"),
        *folder.glob("public/**/*"),
    ]
    return any(source.is_file() and source.stat().st_mtime > made for source in sources)


def _build(folder: Path) -> bool:
    npm = shutil.which("npm")
    if npm is None:
        print("Node is needed once, to build the front end. Install Node 24 and run this again.", file=sys.stderr)
        return False
    if not (folder / "node_modules").is_dir():
        print("The front end's packages are not installed. Run: npm ci --prefix web", file=sys.stderr)
        return False
    print("Building the front end ...", flush=True)
    return subprocess.run([npm, "run", "build"], cwd=folder, check=False).returncode == 0  # noqa: S603


if __name__ == "__main__":
    sys.exit(main())
