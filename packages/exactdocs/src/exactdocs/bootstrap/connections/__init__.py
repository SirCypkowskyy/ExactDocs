"""The bridges one domain is built with, connected to the modules of the domains it asks.

The container hands over a provider's module and gets every bridge the consumer needs from it,
so it names one connection where it would name each bridge and each use case behind it.
"""

from exactdocs.bootstrap.connections._catalog_and_retrieval_for_ingestion import (
    CatalogAndRetrievalForIngestion,
)
from exactdocs.bootstrap.connections._catalog_for_retrieval import CatalogForRetrieval

__all__ = ["CatalogAndRetrievalForIngestion", "CatalogForRetrieval"]
