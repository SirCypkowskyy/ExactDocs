"""The catalog's driven adapters on SQLAlchemy Core, for SQLite and PostgreSQL alike.

``_tables`` describes the tables, ``_rows`` converts rows to models and ``_tags`` writes the tag
filter for each dialect. The adapters are grouped by what they keep: ``_libraries``,
``_manifests`` and the articles of stored manifests, ``_articles``.
"""

from exactdocs.catalog.adapters.driven.sqlite._articles import (
    SqliteArticleCounts,
    SqliteArticleTitles,
    SqliteEntrySearch,
    SqliteImportedTags,
    SqliteInstructionFiles,
    SqliteStoredArticles,
)
from exactdocs.catalog.adapters.driven.sqlite._libraries import (
    SqliteLibraryLogos,
    SqliteLibraryRepository,
)
from exactdocs.catalog.adapters.driven.sqlite._manifests import (
    SqliteManifestCopier,
    SqliteManifestRepository,
)
from exactdocs.catalog.adapters.driven.sqlite._tables import (
    article_contents,
    libraries,
    manifests,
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
