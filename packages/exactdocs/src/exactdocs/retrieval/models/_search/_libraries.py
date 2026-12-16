"""Libraries as the catalog lists them, and how well a name matches one (``resolve-library-id``)."""

from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogLibrary:
    """A library as the catalog lists it. Title and description are untrusted repository text."""

    id: str
    """The library ID, `/owner/repo`."""
    title: str
    """Display title."""
    description: str
    """Short description."""
    source_url: str
    """The repository's URL."""
    default_version: str | None
    """The ref searched when a call names none; ``None`` if unset."""
    versions: tuple[str, ...]
    """Imported refs, sorted: the default version and the most recently imported ones, possibly
    not all; ``version_count`` counts them all."""
    version_count: int
    """How many versions are imported."""
    last_imported_at: datetime | None = None
    """When any version was last imported."""


@dataclass(frozen=True, slots=True, kw_only=True)
class VersionCounts:
    """What one version holds: articles (with at least one chunk) and chunks."""

    articles: int
    """Articles with at least one chunk."""
    chunks: int
    """Chunks."""


class NameMatch(IntEnum):
    """How well a library name matches a library; lower is better. See ``name_match``."""

    ID = 0  # `/owner/repo` or `owner/repo`
    EXACT = 1  # the repo segment or the title, ignoring case and punctuation
    PREFIX = 2  # the repo segment or the title starts with the name
    PART = 3  # the name is inside the ID or title, or all its words are
    DESCRIPTION = 4  # only the description has all its words


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    """A library whose name matched, with how many chunks of its default version match the query."""

    library: CatalogLibrary
    """The library."""
    match: NameMatch
    """How well its name matched."""
    hits: int = 0
    """Chunks of its default version that match the query, capped."""
