"""A logo file fetched from a repository, and the logo a library shows."""

from dataclasses import dataclass, field

from exactdocs.ingestion.models._jobs._problems import ProblemCode


@dataclass(frozen=True, slots=True, kw_only=True)
class FetchedFile:
    """One file of a commit read on its own: its bytes, nothing (absent), or why it was not read."""

    data: bytes | None = None
    """The file's bytes; ``None`` when it is absent or was not read."""
    problem: str | None = None
    """Why it was not read; ``None`` when it was, or is absent."""
    code: ProblemCode | None = None
    """The problem's kind, when the reader names one (``TOO_LARGE``, ``NOT_A_FILE``)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectLogo:
    """A library's logo as an import found it: a checked raster image or a cleaned SVG."""

    path: str
    """The repository path it was read from."""
    content_type: str
    """Its media type, one of ``LOGO_TYPES``."""
    data: bytes = field(repr=False)
    """Its bytes: the file's for a raster image, the cleaned document for an SVG."""
