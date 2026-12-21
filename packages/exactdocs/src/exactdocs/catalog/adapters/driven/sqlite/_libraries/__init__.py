"""The libraries in SQL: their rows, versions, settings, manual tags and logos.

``SqliteLibraryRepository`` extends ``LibraryReads`` with the writes.
"""

from exactdocs.catalog.adapters.driven.sqlite._libraries._logos import SqliteLibraryLogos
from exactdocs.catalog.adapters.driven.sqlite._libraries._repository import SqliteLibraryRepository

__all__ = ["SqliteLibraryLogos", "SqliteLibraryRepository"]
