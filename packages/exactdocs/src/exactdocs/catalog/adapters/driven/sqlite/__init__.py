"""The catalog's driven adapters on SQLAlchemy Core, for SQLite and PostgreSQL alike.

``_tables`` describes the tables, ``_rows`` converts rows to models, ``_tags`` writes the tag
filter for each dialect and ``_article_lookups`` finds stored articles. The adapters themselves
are in ``_unsplit`` until #1038 gives each its own module.
"""

from exactdocs.catalog.adapters.driven.sqlite._tables import (
    article_contents,
    libraries,
    manifests,
)
from exactdocs.catalog.adapters.driven.sqlite._unsplit import (
    SqliteArticleCounts,
    SqliteArticleTitles,
    SqliteEntrySearch,
    SqliteImportedTags,
    SqliteInstructionFiles,
    SqliteLibraryLogos,
    SqliteLibraryRepository,
    SqliteManifestCopier,
    SqliteManifestRepository,
    SqliteStoredArticles,
)

__all__ = [
    "SqliteArticleCounts",
    "SqliteArticleTitles",
    "SqliteEntrySearch",
    "SqliteImportedTags",
    "SqliteInstructionFiles",
    "SqliteLibraryLogos",
    "SqliteLibraryRepository",
    "SqliteManifestCopier",
    "SqliteManifestRepository",
    "SqliteStoredArticles",
    "article_contents",
    "libraries",
    "manifests",
]
