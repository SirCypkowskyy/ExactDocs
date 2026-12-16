"""What the reading tools return: stored chunks, outlines and answers packed into a budget."""

from exactdocs.retrieval.models._search._reading._chunks import (
    DocTarget,
    ManifestChunk,
    StoredChunk,
)
from exactdocs.retrieval.models._search._reading._outlines import (
    Outline,
    OutlineEntry,
    OutlineNode,
    SectionRef,
)
from exactdocs.retrieval.models._search._reading._packing import (
    Detail,
    Packed,
    ResultGrouping,
    default_token_budget,
    pack,
)

__all__ = [
    "Detail",
    "DocTarget",
    "ManifestChunk",
    "Outline",
    "OutlineEntry",
    "OutlineNode",
    "Packed",
    "ResultGrouping",
    "SectionRef",
    "StoredChunk",
    "default_token_budget",
    "pack",
]
