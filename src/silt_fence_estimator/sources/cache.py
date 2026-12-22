"""A small disk cache, so the same question is never put to a public service twice."""

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any


class DiskCache:
    """Files named by the hash of the question. Safe to share between threads: writes are atomic."""

    def __init__(self, folder: Path, *, max_age_days: float | None = None) -> None:
        self.folder = folder
        self.max_age_days = max_age_days

    @staticmethod
    def key(question: dict[str, Any]) -> str:
        text = json.dumps(question, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()

    def path(self, key: str, suffix: str) -> Path:
        return self.folder / key[:2] / f"{key}{suffix}"

    def get(self, key: str, suffix: str) -> bytes | None:
        path = self.path(key, suffix)
        try:
            if self.max_age_days is not None:
                age_days = (time.time() - path.stat().st_mtime) / 86_400
                if age_days > self.max_age_days:
                    return None
            return path.read_bytes()
        except FileNotFoundError:
            return None

    def put(self, key: str, suffix: str, content: bytes) -> Path:
        path = self.path(key, suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".part-")
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(content)
            Path(temporary).replace(path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        return path
