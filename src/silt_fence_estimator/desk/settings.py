"""What can be set from outside. Every value has a default that works on one computer."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

SEEDED_PASSWORD = "hold-the-line"  # noqa: S105  (the seeded office sign-in, printed in the README)


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("var")
    host: str = "127.0.0.1"
    port: int = 8150
    office_password: str = SEEDED_PASSWORD
    public_url: str = "http://localhost:8150"
    secure_cookies: bool = False
    allow_network: bool = True  # off: only ground and addresses already on this computer

    @classmethod
    def read(cls, environment: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if environment is None else environment
        port = int(env.get("SILT_FENCE_PORT") or cls.port)
        public_url = (env.get("SILT_FENCE_PUBLIC_URL") or f"http://localhost:{port}").rstrip("/")
        return cls(
            data_dir=Path(env.get("SILT_FENCE_DATA_DIR") or cls.data_dir),
            host=env.get("SILT_FENCE_HOST") or cls.host,
            port=port,
            office_password=env.get("SILT_FENCE_OFFICE_PASSWORD") or cls.office_password,
            public_url=public_url,
            secure_cookies=public_url.startswith("https://"),
            allow_network=(env.get("SILT_FENCE_OFFLINE") or "0") in ("", "0", "no", "false"),
        )


def load_env_file(path: Path) -> None:
    """KEY=value lines into the environment. A value that is already set wins."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))
