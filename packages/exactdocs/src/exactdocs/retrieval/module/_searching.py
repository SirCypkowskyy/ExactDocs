"""The use cases that search and read one library's chunks, or resolve which library is meant."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.module._inputs import CatalogReads, SearchPolicy
from exactdocs.retrieval.module._shared import Foundation
from exactdocs.retrieval.ports.driving import (
    ArticleOutline,
    QueryDocs,
    ReadChunk,
    ResolveLibraryId,
    ResolveLibraryName,
    SearchAllLibraries,
    SearchDocs,
    SearchDocsText,
)
from exactdocs.retrieval.use_cases import (
    ArticleOutlineUseCase,
    QueryDocsUseCase,
    ReadChunkUseCase,
    ResolveLibraryIdUseCase,
    ResolveLibraryNameUseCase,
    SearchAllLibrariesUseCase,
    SearchDocsTextUseCase,
    SearchDocsUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Searches:
    """Searching and reading, the ports of ``RetrievalModule`` with the same names."""

    search_docs: SearchDocs
    """Searches one exact library version (``search_docs``)."""
    search_docs_text: SearchDocsText
    """The same search, for ``search_docs``' text: its chunks and budget (#748)."""
    search_all_libraries: SearchAllLibraries
    """Searches the default version of every library (``search_all_docs``)."""
    query_docs: QueryDocs
    """Whole chunks of one version within a size budget (``query-docs``)."""
    read_chunk: ReadChunk
    """One chunk verbatim by its ID (``read_chunk``)."""
    article_outline: ArticleOutline
    """An article's heading tree with chunk IDs (MCP, REST, and the agentic mode)."""
    resolve_library_id: ResolveLibraryId
    """Libraries matching a name (``resolve-library-id``)."""
    resolve_library_name: ResolveLibraryName
    """The one library a name means, for a tool given a name instead of an ID (#573)."""

    @classmethod
    def build(cls, *, catalog: CatalogReads, policy: SearchPolicy, shared: Foundation) -> Self:
        """Build the searches over the shared modes and indexes.

        Args:
            catalog: The versions, libraries and articles a search resolves.
            policy: Library roles, and the size budget of ``query-docs``.
            shared: The modes, indexes and tracer.

        Returns:
            The searches.
        """
        versions, access, tracer = catalog.searchable, policy.access, shared.tracer
        chunks, search, modes = shared.backends.chunks, shared.backends.search, shared.modes
        search_docs = SearchDocsUseCase(
            versions=versions,
            known=catalog.known_versions,
            libraries=catalog.libraries,
            modes=modes,
            chunks=chunks,
            tracer=tracer,
            access=access,
        )
        return cls(
            search_docs=search_docs,
            search_docs_text=SearchDocsTextUseCase(
                search=search_docs, token_budget=policy.query_docs_token_budget
            ),
            search_all_libraries=SearchAllLibrariesUseCase(
                defaults=catalog.defaults,
                versions=versions,
                search=search,
                chunks=chunks,
                tracer=tracer,
                access=access,
                modes=modes,
            ),
            query_docs=QueryDocsUseCase(
                versions=versions,
                known=catalog.known_versions,
                modes=modes,
                chunks=chunks,
                token_budget=policy.query_docs_token_budget,
                tracer=tracer,
                access=access,
            ),
            read_chunk=ReadChunkUseCase(
                versions=versions,
                manifests=catalog.manifests,
                chunks=chunks,
                renames=catalog.renames,
                suggestions=catalog.suggestions,
                access=access,
            ),
            article_outline=ArticleOutlineUseCase(
                versions=versions,
                known=catalog.known_versions,
                chunks=chunks,
                suggestions=catalog.suggestions,
                access=access,
            ),
            resolve_library_id=ResolveLibraryIdUseCase(
                libraries=catalog.libraries,
                versions=versions,
                search=search,
                chunks=chunks,
                tracer=tracer,
                access=access,
            ),
            resolve_library_name=ResolveLibraryNameUseCase(
                libraries=catalog.libraries, access=access
            ),
        )
