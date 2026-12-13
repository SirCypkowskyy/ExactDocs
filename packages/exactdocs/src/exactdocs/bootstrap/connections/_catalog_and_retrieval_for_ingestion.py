"""Ingestion's driven ports that the catalog and retrieval serve."""

from dataclasses import dataclass
from typing import Self

from exactdocs.bootstrap.bridges import CatalogRemovals
from exactdocs.bootstrap.connections._catalog_for_ingestion import CatalogForIngestion
from exactdocs.bootstrap.connections._retrieval_for_ingestion import RetrievalForIngestion
from exactdocs.catalog import CatalogModule
from exactdocs.retrieval import RetrievalModule


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogAndRetrievalForIngestion:
    """Every bridge ingestion is built with, by the domain that serves it."""

    catalog: CatalogForIngestion
    """The bridges to the catalog."""
    retrieval: RetrievalForIngestion
    """The bridges to retrieval."""
    removals: CatalogRemovals
    """Removes a version or a library from the catalog, then a library from retrieval."""

    @classmethod
    def of(cls, *, catalog: CatalogModule, retrieval: RetrievalModule) -> Self:
        """Connect ingestion's bridges to the two domains.

        Args:
            catalog: The catalog domain.
            retrieval: The retrieval domain.

        Returns:
            The bridges.
        """
        return cls(
            catalog=CatalogForIngestion.of(catalog),
            retrieval=RetrievalForIngestion.of(retrieval),
            removals=CatalogRemovals(
                version_remover=catalog.remove_version,
                library_remover=catalog.remove_library,
                forget_library=retrieval.forget_library,
            ),
        )
