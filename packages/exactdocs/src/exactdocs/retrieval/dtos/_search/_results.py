"""Search results: one result, and the results of a search in one version or across libraries."""

import operator
from typing import Self

from pydantic import ConfigDict, Field

from exactdocs.retrieval.constants._doubts import MAX_LISTED_LIBRARY_COUNTS
from exactdocs.retrieval.constants._queries import (
    EXPLORED_PATH_DESCRIPTION,
    JUSTIFICATION_DESCRIPTION,
)
from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.dtos._search._runs import CoverageOut, RetrievalOut
from exactdocs.retrieval.models import SearchableVersion, SearchHit, StoredChunk, source_link
from exactdocs_kernel import NOTICE


class Span(Dto):
    """A `[start, end)` range of characters."""

    start: int
    """Offset of the first character."""
    end: int
    """Offset just past the last character."""


class SearchResultOut(Dto):
    """One verbatim result with where it lives and how to read around it."""

    chunk_id: str
    """The chunk's ID: `read_chunk` returns it whole."""
    article_path: str
    """Path of the chunk's article in the repository, e.g. `docs/guide/auth.md`."""
    heading_path: list[str]
    """The chunk's heading and those above it, outermost first; empty before the first heading."""
    anchor: str
    """Anchor of the chunk's heading in the article; empty when it has none."""
    position: int
    """0-based index of the chunk in its article."""
    total: int
    """Number of chunks of the article."""
    prev_chunk_id: str | None
    """The chunk before it in the article, for `read_chunk`; null for the first."""
    next_chunk_id: str | None
    """The chunk after it in the article, for `read_chunk`; null for the last."""
    commit_sha: str
    """The commit the version was imported at."""
    source_url: str | None
    """Link to the section at the commit; null when the host is unknown."""
    tags: list[str]
    """The article's tags."""
    score: float
    """Higher is better; only comparable within one search."""
    snippet: str
    """Verbatim text of the chunk, possibly cut at either end."""
    highlights: list[Span]
    """Offsets into `snippet` of the words that matched."""
    justification: str | None = Field(default=None, description=JUSTIFICATION_DESCRIPTION)
    """Why the agent picked this chunk; its schema description is ``JUSTIFICATION_DESCRIPTION``."""
    explored_path: list[str] = Field(default_factory=list, description=EXPLORED_PATH_DESCRIPTION)
    """The agent's read calls up to this chunk; its schema description is
    ``EXPLORED_PATH_DESCRIPTION``."""
    group: int | None = None
    """Grouped by article (`group_by` `article`): the 1-based rank of this result's article.
    An article's results come together, best first, and its group takes the place of its best
    result. Null when the results are not grouped."""

    @classmethod
    def from_models(cls, version: SearchableVersion, stored: StoredChunk, hit: SearchHit) -> Self:
        """Combine a hit with its chunk row and the version it was found in.

        Args:
            version: The version searched.
            stored: The hit's chunk with its row.
            hit: The hit.

        Returns:
            The result.
        """
        row, chunk = stored.row, stored.chunk
        return cls(
            chunk_id=row.chunk_id,
            article_path=row.article_path,
            heading_path=list(chunk.heading_path),
            anchor=chunk.anchor,
            position=row.position,
            total=row.total,
            prev_chunk_id=row.prev_chunk_id,
            next_chunk_id=row.next_chunk_id,
            commit_sha=version.commit_sha,
            source_url=source_link(version, row.article_path, chunk.anchor),
            tags=list(row.tags),
            score=hit.score,
            snippet=hit.snippet,
            highlights=[Span(start=a, end=b) for a, b in hit.highlights],
            justification=hit.justification,
            explored_path=list(hit.explored_path),
        )


class SearchDocsResult(Dto):
    """Results of one search, best first, with the version and the way they were found."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    notice: str = Field(default=NOTICE)
    """Untrusted-content notice; read it before the results."""
    library: str
    """Library ID, `/owner/repo`."""
    version: str
    """The exact ref that answered (the default version when none was asked)."""
    commit_sha: str
    """The commit the version was imported at."""
    retrieval: RetrievalOut
    """How the search ran: the mode that answered, who chose it, the steps with their models
    and, when a cheaper mode answered than the one chosen, which and why."""
    coverage: CoverageOut
    """How much of the index the answer stands on."""
    results: list[SearchResultOut]
    """The results, best first, or grouped by article (`group`); empty when nothing matched."""
    missing_words: list[str] = Field(default_factory=list, exclude_if=operator.not_)
    """Words of the query that none of the results holds, common English words aside: the results
    may not answer that part of it. Absent when they hold every word or a reranker read them."""
    related_libraries: list[str] = Field(default_factory=list, exclude_if=operator.not_)
    """IDs of other libraries imported from the same repository, which may hold what this one
    does not: named when nothing matched, the match is weak or the results miss words."""
    notes: list[str] = Field(default_factory=list, exclude_if=operator.not_)
    """How the request was read where it differs from what was sent: a ref read as the one
    imported version it names but for a leading `v`. Absent when it was read as sent."""


class RankedChunkOut(Dto):
    """A result of a search with its chunk's whole text, for ``search_docs``' text (#748)."""

    result: SearchResultOut
    """The result."""
    content: str
    """Its chunk's whole text."""


class SearchDocsTextResult(Dto):
    """A search as ``search_docs``' text needs it (#748): never sent as JSON.

    The structured content and the REST API send ``found``; the text carries the chunks whole,
    in the search's rank, within ``token_budget``.
    """

    found: SearchDocsResult
    """The search's results, as the structured content sends them."""
    ranked: list[RankedChunkOut]
    """The same results with their chunks, in the search's rank (before any grouping): scores
    mix two scales when a reranker scored only its top N."""
    token_budget: int
    """Size of the text, in estimated tokens: the operator's, else ``text_budget``'s."""
    whole_first: bool
    """Whether the best chunk may come whole past the budget: not under an operator's budget."""


class LibrarySearchResultOut(SearchResultOut):
    """A result of a search across libraries: also names the library and version it came from."""

    library: str
    """Library ID, `/owner/repo`, of the library the result is from."""
    version: str
    """The default version of that library, the one searched."""
    bm25_rank: int | None = None
    """Its 1-based rank in the search's BM25 ranking; null when BM25 did not rank it (`vector`,
    or a `hybrid` result only the vectors found)."""
    vector_rank: int | None = None
    """Its 1-based rank in the search's vector ranking; null when the vectors did not rank it
    (`bm25`, or a `hybrid` result only BM25 found)."""

    @classmethod
    def of(cls, version: SearchableVersion, stored: StoredChunk, hit: SearchHit) -> Self:
        """Like ``from_models``, plus the library and version.

        Args:
            version: The version searched.
            stored: The hit's chunk with its row.
            hit: The hit.

        Returns:
            The result, naming its library and version.
        """
        result = SearchResultOut.from_models(version, stored, hit)
        return cls(
            **dict(result),
            library=version.library,
            version=version.version,
            bm25_rank=hit.bm25_rank,
            vector_rank=hit.vector_rank,
        )


class LibraryFacetOut(Dto):
    """How many chunks of one library's default version match the query."""

    library: str
    """Library ID, `/owner/repo`."""
    version: str
    """Its default version, the one searched."""
    commit_sha: str
    """The commit that version was imported at."""
    matches: int
    """All matching chunks, not capped by `limit`."""


class SearchAllResult(Dto):
    """Results across libraries, best first, with the libraries that answer and their counts."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    notice: str = Field(default=NOTICE)
    """Untrusted-content notice; read it before the results."""
    retrieval: RetrievalOut
    """How the search ran: the mode that answered (the one asked for, or `bm25` when the vectors
    could not be used, with `wanted` and `fallback_reason`), who chose it and the steps with
    their models."""
    coverage: CoverageOut
    """How much of the index the answer stands on."""
    libraries_searched: int
    """Libraries whose default version was searched for `libraries`' counts: every readable one
    (up to a cap), the chosen ones included. With libraries chosen, `results` come from those
    only, so this can count libraries that no result can come from."""
    libraries_omitted: int
    """Libraries with a default version left out because there are too many."""
    libraries_without_vectors: list[str] = Field(default_factory=list)
    """Libraries searched but left out of the vector ranking (`vector`, `hybrid`): AI is off for
    them, or their default version is not embedded with the current model yet."""
    libraries: list[LibraryFacetOut]
    """Libraries with at least one BM25 match, most matches first. Never narrowed."""
    results: list[LibrarySearchResultOut]
    """The results, best first or grouped by library and article (`group`), each naming its
    library and version."""


class SearchAllToolResult(SearchAllResult):
    """What ``search_all_docs`` answers: ``libraries`` holds only the leading counts (#1198)."""

    more_libraries: int = Field(default=0, exclude_if=operator.not_)
    """Libraries that match too but are left out of `libraries`; absent when all are listed."""
    more_without_vectors: int = Field(default=0, exclude_if=operator.not_)
    """Libraries left out of `libraries_without_vectors`; absent when all are listed."""

    @classmethod
    def leading(cls, found: SearchAllResult) -> Self:
        """Keep the first ``MAX_LISTED_LIBRARY_COUNTS`` of each list of libraries.

        Args:
            found: The search's whole result.

        Returns:
            The result, with how many libraries each list left out.
        """
        cap = MAX_LISTED_LIBRARY_COUNTS
        whole = cls(
            **dict(found),
            more_libraries=max(0, len(found.libraries) - cap),
            more_without_vectors=max(0, len(found.libraries_without_vectors) - cap),
        )
        return whole.model_copy(
            update={
                "libraries": found.libraries[:cap],
                "libraries_without_vectors": found.libraries_without_vectors[:cap],
            }
        )
