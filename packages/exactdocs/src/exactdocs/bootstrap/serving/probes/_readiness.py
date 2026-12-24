"""What readiness answers."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class Readiness(BaseModel):
    """Readiness payload: whether this instance can serve requests now."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    status: Literal["ready", "not_ready"]
    """`ready` (HTTP 200) or `not_ready` (HTTP 503)."""
    reason: str | None = None
    """Why it is not ready, as a short sentence; null when ready."""
