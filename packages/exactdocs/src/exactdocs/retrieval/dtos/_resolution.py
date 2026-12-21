"""Turning a library name into library IDs: the ranked matches, or the one library it means."""

from datetime import datetime
from typing import Self

from pydantic import Field, field_validator

from exactdocs.retrieval.constants._queries import (
    LIBRARY_VERSIONS_DESCRIPTION,
    MAX_QUERY,
    QUERY_HITS_DESCRIPTION,
    RESOLVED_MATCHES_DESCRIPTION,
)
from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.models import Candidate
from exactdocs_kernel import MAX_NAME


class ResolveLibraryIdQuery(Dto):
    """A library name as an agent writes it, and what the agent is trying to do."""

    library_name: str = Field(min_length=1, max_length=MAX_NAME)
    """Library name, e.g. 'Next.js'; matched against IDs, titles and descriptions."""
    query: str | None = Field(default=None, max_length=MAX_QUERY)
    """What the agent wants to look up; libraries documenting it rank higher. Blank or none:
    the libraries are ranked by their name alone (context7 treats it as optional context)."""

    @field_validator("query", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        """Treat a blank query as none.

        Args:
            value: The raw field.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value


class ResolveLibraryNameQuery(Dto):
    """A library name given where a tool wants a library ID (#573)."""

    name: str = Field(min_length=1, max_length=MAX_NAME)
    """The name as the agent wrote it, e.g. 'TanStack Query'."""


class ResolvedLibraryOut(Dto):
    """The one library a name means."""

    name: str
    """The name as it was given."""
    id: str
    """The library's ID, `/owner/repo`."""


class LibraryMatchOut(Dto):
    """A matching library. Title and description are untrusted repository text."""

    id: str
    """Library ID, `/owner/repo`, for `query-docs` and `search_docs`."""
    title: str
    """Display title (untrusted repository text)."""
    description: str
    """Short description (untrusted repository text)."""
    source_url: str
    """The repository's URL."""
    default_version: str
    """The ref searched when a call names none."""
    versions: list[str] = Field(description=LIBRARY_VERSIONS_DESCRIPTION)
    """Imported refs: its schema description is ``LIBRARY_VERSIONS_DESCRIPTION``."""
    version_count: int
    """How many versions are imported."""
    last_imported_at: datetime | None = Field(default=None)
    """When any version was last imported."""
    articles: int
    """Articles of the default version."""
    chunks: int
    """Chunks of the default version."""
    query_hits: int = Field(description=QUERY_HITS_DESCRIPTION)
    """Chunks matching the query, capped; its schema description is ``QUERY_HITS_DESCRIPTION``."""

    @classmethod
    def from_candidate(cls, candidate: Candidate, articles: int, chunks: int) -> Self:
        """Map a ranked candidate and its default version's counts.

        Args:
            candidate: The ranked library.
            articles: Articles of its default version.
            chunks: Chunks of its default version.

        Returns:
            The match.
        """
        lib = candidate.library
        return cls(
            id=lib.id,
            title=lib.title,
            description=lib.description,
            source_url=lib.source_url,
            default_version=lib.default_version or "",
            versions=list(lib.versions),
            version_count=lib.version_count,
            last_imported_at=lib.last_imported_at,
            articles=articles,
            chunks=chunks,
            query_hits=candidate.hits,
        )


class ResolveLibraryIdResult(Dto):
    """Matching libraries, best first; empty when nothing matches."""

    matches: list[LibraryMatchOut] = Field(description=RESOLVED_MATCHES_DESCRIPTION)
    """The matches, best first; its schema description is ``RESOLVED_MATCHES_DESCRIPTION``."""
