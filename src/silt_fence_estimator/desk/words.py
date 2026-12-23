"""What people type or paste, made fit for a list, a drawing and a PDF."""

import unicodedata
from typing import Any

from pydantic import AfterValidator, BeforeValidator
from pydantic_core import PydanticCustomError

from silt_fence_estimator.desk.pdf import cannot_print

UNSEEN = {"Cf", "Cn", "Co", "Cs"}  # direction marks, spaces without a width, codes that stand for nothing


def _lines(text: str) -> list[str]:
    """Accents joined to their letters, every run of blanks and control characters one space, the unseen left out."""
    lines = []
    for line in unicodedata.normalize("NFC", text).splitlines():
        kinds = [(one, unicodedata.category(one)) for one in line]
        seen = "".join(" " if kind == "Cc" else one for one, kind in kinds if kind not in UNSEEN)
        lines.append(" ".join(seen.split()))
    return lines


def one_line(text: Any) -> Any:
    return " ".join(line for line in _lines(text) if line) if isinstance(text, str) else text


def some_lines(text: Any) -> Any:
    return "\n".join(_lines(text)).strip() if isinstance(text, str) else text


def _printable(text: str) -> str:
    if one := cannot_print(text):
        raise PydanticCustomError("not_printable", "It cannot be printed: {one}", {"one": one})
    return text


# Put after the Field of a value, so that its length is counted once the words are clean.
ONE_LINE = BeforeValidator(one_line)
SOME_LINES = BeforeValidator(some_lines)
PRINTABLE = AfterValidator(_printable)
