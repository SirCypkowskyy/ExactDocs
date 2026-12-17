"""What retrieval reads from the catalog: versions, libraries, articles and their files."""

from dataclasses import dataclass

from exactdocs.retrieval.ports.driven import (
    ActiveManifests,
    ArticleSuggestions,
    ArticleTitles,
    DefaultVersions,
    InstructionFiles,
    Libraries,
    LibraryVersions,
    RenamedPaths,
    SearchableVersions,
    VersionArticles,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogReads:
    """The catalog's side of retrieval: which versions exist and what their articles hold."""

    searchable: SearchableVersions
    """Resolves a library version to the manifest a search may run on."""
    libraries: Libraries
    """The catalog's libraries, for ``resolve-library-id``."""
    defaults: DefaultVersions
    """Every library's default version, for searches across libraries."""
    manifests: ActiveManifests
    """Which manifests the catalog holds as active or pending."""
    renames: RenamedPaths | None = None
    """Finds where a stale chunk's article went, for ``stale_chunk`` errors."""
    suggestions: ArticleSuggestions | None = None
    """Finds close article paths, for an outline of a path that is missing and a stale chunk
    whose article is gone."""
    known_versions: LibraryVersions | None = None
    """Every library's imported versions: a ref with or without a leading ``v`` finds its
    version, and a ref that names none is told them (#605). Without it only the exact ref
    answers."""
    article_titles: ArticleTitles | None = None
    """The titles embedded with each chunk."""
    version_articles: VersionArticles | None = None
    """Lists and reads a version's articles for the agent."""
    instruction_files: InstructionFiles | None = None
    """Reads a manifest's ``AGENTS.md`` / ``CLAUDE.md`` files for a library with repo guidance on
    (RET-08)."""
