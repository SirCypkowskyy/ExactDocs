"""An image an article references that the repository does not have at the commit."""

from dataclasses import dataclass

from exactdocs.ingestion.models import ProblemCode


@dataclass(frozen=True, slots=True, kw_only=True)
class MissingImage:
    """The repository has no file at this path (at the commit)."""

    path: str
    """The referenced path."""
    code: ProblemCode = ProblemCode.MISSING_IMAGE
    """Always ``missing_image``."""
    reason: str = "no such file in the repository at this commit"
    """Why it is listed."""
