"""The service: how to reach it, and what both backends ask of it."""

from exactdocs.retrieval.adapters.driven.azure_search_index._service._connection import (
    Connection,
    Transport,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._service._credentials import (
    Credential,
    ThreadedCredential,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._service._documents import Service
from exactdocs.retrieval.adapters.driven.azure_search_index._service._query import Query

__all__ = ["Connection", "Credential", "Query", "Service", "ThreadedCredential", "Transport"]
