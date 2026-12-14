"""Size and coupling thresholds shared with the web analyzer."""

import json
from typing import Final

from archcheck.constants._paths import PACKAGES

_LIMITS: Final[dict[str, int]] = json.loads(
    (PACKAGES.parent / "web/scripts/constants.json").read_text(encoding="utf-8")
)["limits"]
"""Thresholds shared with the web analyzer."""
MAX_LINES: Final[int] = _LIMITS["MAX_LINES"]
"""Physical lines allowed in one module, including a final unterminated line."""
MAX_OUT: Final[int] = _LIMITS["MAX_OUT"]
"""Review threshold for outgoing dependencies and builder inputs."""
MAX_IN: Final[int] = _LIMITS["MAX_IN"]
"""Review threshold for incoming dependencies."""
