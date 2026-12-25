"""The JSON of context7's REST API, field for field, with our additions."""

import operator
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from exactdocs.retrieval.constants import (
    C7_VERSIONS_DESCRIPTION,
    CHARS_PER_TOKEN,
    POINTER_TEXT,
)
from exactdocs.retrieval.dtos import (
    LibraryMatchOut,
    QueryDocsResult,
)
from exactdocs_kernel import NOTICE


class _Camel(BaseModel):
    """context7's field names (camelCase) on the wire."""

    model_config = ConfigDict(
        use_attribute_docstrings=True,
        alias_generator=to_camel,
        populate_by_name=True,
        json_schema_serialization_defaults_required=True,
    )


class C7Library(_Camel):
    """One entry of context7's ``/v2/libs/search`` ``results``; the last three are ours."""

    id: str
    """Library ID, `/owner/repo`, for `libraryId`."""
    title: str
    """Display title (untrusted repository text)."""
    description: str
    """Short description (untrusted repository text)."""
    branch: str
    """The default version (context7: the tracked branch)."""
    state: Literal["finalized"] = "finalized"
    """Always `finalized`: only imported libraries are listed."""
    total_snippets: int
    """Chunks of the default version."""
    versions: list[str] = Field(description=C7_VERSIONS_DESCRIPTION)
    """Imported refs: its schema description is ``C7_VERSIONS_DESCRIPTION``."""
    last_update_date: datetime | None = Field(default=None)
    """When any version was last imported."""
    source_url: str
    """The repository's URL."""
    default_version: str
    """The ref searched when a call names none (the same as `branch`)."""
    articles: int
    """Articles of the default version."""

    @classmethod
    def from_match(cls, match: LibraryMatchOut) -> C7Library:
        """Map a resolved library.

        Args:
            match: The library as ``resolve-library-id`` found it.

        Returns:
            The entry in context7's shape.
        """
        return cls(
            id=match.id,
            title=match.title,
            description=match.description,
            branch=match.default_version,
            last_update_date=match.last_imported_at,
            total_snippets=match.chunks,
            versions=match.versions,
            source_url=match.source_url,
            default_version=match.default_version,
            articles=match.articles,
        )


class C7SearchResponse(_Camel):
    """context7's ``/v2/libs/search`` response, plus the untrusted-content notice."""

    notice: str = Field(default=NOTICE)
    """Untrusted-content notice; read it before the results."""
    results: list[C7Library]
    """Matching libraries, best first; empty when nothing matches."""
    search_filter_applied: bool = False
    """Always false: context7's field, no search filter is applied here."""


class C7InfoSnippet(_Camel):
    """One chunk, as context7's ``info_snippets`` entry (``code_snippets`` stay empty)."""

    page_id: str
    """Link to the section at the commit, or the article path when the host is unknown."""
    breadcrumb: str
    """The section's heading path joined with ` > `, or the article path when it has none."""
    content: str
    """The chunk's text, verbatim; for a chunk too large for the budget, the pointer text."""
    content_tokens: int
    """Estimated tokens of `content`, from its length."""
    rank: int
    """1-based position, best first."""
    chunk_id: str
    """The chunk's ID, for `GET /chunks/{chunk_id}` or `read_chunk`."""


class C7ContextResponse(_Camel):
    """context7's ``/v2/context`` JSON response, plus the untrusted-content notice."""

    notice: str = Field(default=NOTICE)
    """Untrusted-content notice; read it before the results."""
    code_snippets: list[dict[str, Any]] = Field(default=[])
    """Always empty: chunks are not split into code and prose."""
    info_snippets: list[C7InfoSnippet]
    """The chunks that fit the size budget, best first."""
    omitted: int
    """Matching chunks that did not fit the size budget."""
    notes: list[str] = Field(default_factory=list, exclude_if=operator.not_)
    """How the request was read where it differs from what was sent: a ref read as the one
    imported version it names but for a leading `v`. Absent when it was read as sent."""

    @classmethod
    def from_result(cls, result: QueryDocsResult) -> C7ContextResponse:
        """Map the sections, best first.

        Args:
            result: The ``query-docs`` answer.

        Returns:
            The response in context7's shape.
        """
        snippets = []
        for rank, s in enumerate(result.sections, 1):
            sent = POINTER_TEXT if s.too_large else s.content  # what the text response sends too
            snippets.append(
                C7InfoSnippet(
                    page_id=s.source,
                    breadcrumb=s.title,
                    content=sent,
                    content_tokens=len(sent) // CHARS_PER_TOKEN,
                    rank=rank,
                    chunk_id=s.chunk_id,
                )
            )
        return cls(info_snippets=snippets, omitted=result.omitted, notes=result.notes)
