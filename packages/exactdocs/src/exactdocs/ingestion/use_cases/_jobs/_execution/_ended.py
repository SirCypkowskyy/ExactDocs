"""How a job's handler ended, when it was not cancelled."""

from dataclasses import dataclass

from exactdocs.ingestion.constants import UNEXPECTED_ERROR


@dataclass(frozen=True, slots=True, kw_only=True)
class Ended:
    """How a job's handler ended, when it was not cancelled."""

    failure: str | None = None
    """Why it failed, for users; ``None`` when it succeeded."""
    code: str = UNEXPECTED_ERROR
    """The stable code of ``failure``."""
