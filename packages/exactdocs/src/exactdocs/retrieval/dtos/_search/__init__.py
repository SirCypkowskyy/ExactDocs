"""Searches: the queries, the results and how a search ran."""

from exactdocs.retrieval.dtos._search._queries import SearchAllQuery, SearchDocsQuery
from exactdocs.retrieval.dtos._search._results import (
    LibraryFacetOut,
    LibrarySearchResultOut,
    RankedChunkOut,
    SearchAllResult,
    SearchAllToolResult,
    SearchDocsResult,
    SearchDocsTextResult,
    SearchResultOut,
    Span,
)
from exactdocs.retrieval.dtos._search._runs import CoverageOut, RetrievalOut, RetrievalStepOut

__all__ = [
    "CoverageOut",
    "LibraryFacetOut",
    "LibrarySearchResultOut",
    "RankedChunkOut",
    "RetrievalOut",
    "RetrievalStepOut",
    "SearchAllQuery",
    "SearchAllResult",
    "SearchAllToolResult",
    "SearchDocsQuery",
    "SearchDocsResult",
    "SearchDocsTextResult",
    "SearchResultOut",
    "Span",
]
