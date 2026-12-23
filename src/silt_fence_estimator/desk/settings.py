"""What can be set from outside. Every value has a default that works on one computer."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

SEEDED_PASSWORD = "hold-the-line"  # noqa: S105  (the seeded office sign-in, printed in the README)


class SettingsError(ValueError):
    """A value that cannot work. The message names the variable."""


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("var")
    host: str = "127.0.0.1"
    port: int = 8150
    office_password: str = SEEDED_PASSWORD
    public_url: str = ""  # goes into the links to quotes; empty leaves that to the browser that copies one
    secure_cookies: bool = False
    allow_network: bool = True  # off: only ground and addresses already on this computer

    @classmethod
    def read(cls, environment: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if environment is None else environment
        public_url = (env.get("SILT_FENCE_PUBLIC_URL") or cls.public_url).rstrip("/")
        parts = urlsplit(public_url)
        if public_url and (parts.scheme not in ("http", "https") or not parts.netloc or parts.path):
            raise SettingsError(
                f"SILT_FENCE_PUBLIC_URL is {public_url!r}. It has to be a whole address and no more, "
                "for instance https://desk.toeline.test"
            )
        port = env.get("SILT_FENCE_PORT") or str(cls.port)
        if not port.isdecimal() or not 0 < int(port) < 65_536:
            raise SettingsError(f"SILT_FENCE_PORT is {port!r}. It has to be a number from 1 to 65535.")
        return cls(
            data_dir=Path(env.get("SILT_FENCE_DATA_DIR") or cls.data_dir),
            host=env.get("SILT_FENCE_HOST") or cls.host,
            port=int(port),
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
