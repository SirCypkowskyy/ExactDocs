"""One search request."""

from collections.abc import Sequence
from dataclasses import dataclass

from azure.search.documents.models import VectorizedQuery


@dataclass(frozen=True, slots=True, kw_only=True)
class Query:
    """One search request, as the backends ask it of an index."""

    where: str | None = None
    """The OData filter."""
    terms: Sequence[str] = ()
    """The words matched (any of them, in the word fields, weighted); none: no full-text part."""
    vectors: Sequence[VectorizedQuery] = ()
    """The vector query, if any (with words too: Azure's hybrid query)."""
    order_by: Sequence[str] = ()
    """The ``$orderby`` clauses; none: by score."""
    select: Sequence[str] = ("manifest_id", "chunk_id")
    """The fields returned."""
    top: int = 0
    """The most results returned."""
    facets: Sequence[str] = ()
    """The facet expressions."""
    total: bool = False
    """Whether to count every match (``$count``)."""
    semantic: str | None = None
    """The semantic configuration that reranks the results, if any (``semanticConfiguration``)."""
    semantic_query: str | None = None
    """The plain text the semantic ranker reads (``semanticQuery``); with ``semantic``."""
