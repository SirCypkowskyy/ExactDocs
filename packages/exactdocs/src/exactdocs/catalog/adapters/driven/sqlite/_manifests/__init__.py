"""The manifests in SQL: stored, read, renamed, activated, removed and copied.

``SqliteManifestRepository`` is built up one topic at a time: ``ManifestStore`` reads manifests
and holds the write transaction, ``ManifestEntries`` reads what a manifest holds,
``ManifestRenames`` its renames, ``ManifestRemoval`` removes manifests, and the repository adds
storing and activating one.
"""

from exactdocs.catalog.adapters.driven.sqlite._manifests._copier import SqliteManifestCopier
from exactdocs.catalog.adapters.driven.sqlite._manifests._repository import SqliteManifestRepository

__all__ = ["SqliteManifestCopier", "SqliteManifestRepository"]
