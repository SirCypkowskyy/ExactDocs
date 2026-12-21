"""Why an import leaves a file out of a version."""

from dataclasses import dataclass

from exactdocs.ingestion.models import ProblemCode


@dataclass(frozen=True, slots=True, kw_only=True)
class Skip:
    """Why a file is left out of the version (never echoes its content)."""

    code: ProblemCode
    """What kind of problem it is."""
    reason: str
    """Why, in words for users."""
    path: str = ""
    """The file's repository path, once known."""
