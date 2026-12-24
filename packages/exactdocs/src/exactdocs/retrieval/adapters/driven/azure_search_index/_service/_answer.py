"""What one search returned."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.azure_search_index._rows import Document


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    """What a search returned."""

    rows: list[Document]
    """The results."""
    facets: Mapping[str, list[Document]]
    """The facets' values and counts, by field."""
    count: int
    """Every match, when ``total`` was asked; else 0."""
