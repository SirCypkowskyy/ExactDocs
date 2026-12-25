"""The manifests in memory: stored, read, renamed, activated, removed and copied.

``InMemoryManifestRepository`` is built up like the SQL one: ``ManifestReads`` holds the state and
reads it, ``ManifestRemoval`` removes manifests, and the repository adds the other writes.
"""

from exactdocs.catalog.adapters.driven.memory._manifests._copier import InMemoryManifestCopier
from exactdocs.catalog.adapters.driven.memory._manifests._repository import (
    InMemoryManifestRepository,
)

__all__ = ["InMemoryManifestCopier", "InMemoryManifestRepository"]
