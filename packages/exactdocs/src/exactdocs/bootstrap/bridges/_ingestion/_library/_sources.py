"""Ingestion reads a library's repository, rules and renames, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetLibraryQuery, ListRenamesQuery
from exactdocs.catalog.ports.driving import GetLibrary, ListRenames
from exactdocs.ingestion.models import (
    ChunkingConfig,
    GitRename,
    ImportedRef,
    ImportSource,
    PathSelection,
    RefKind,
    RepositoryUrl,
    TagRule,
    VersionOrigin,
)
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogLibrarySources:
    """Implements ``ingestion.ports.driven.LibrarySources`` using the catalog."""

    get_library: GetLibrary
    """The catalog's library read: repository, settings and versions."""
    list_renames: ListRenames
    """The catalog's rename map of a version."""

    async def renames_of(self, library: str, ref: str) -> list[GitRename]:
        """Return the rename map the version serves; empty when it has none or is unknown.

        Args:
            library: The library ID.
            ref: The version.

        Returns:
            The renames.
        """
        try:
            found = await self.list_renames(ListRenamesQuery(library=library, ref=ref))
        except NotFoundError:
            return []
        return [
            GitRename(old_path=r.old_path, new_path=r.new_path, similarity=r.similarity)
            for r in found.renames
        ]

    async def get(self, library: str) -> ImportSource:
        """Read the library's repository, selection and tag rules; ``NotFoundError`` if unknown.

        Args:
            library: The library ID.

        Returns:
            What an import of the library needs.
        """
        detail = await self.get_library(GetLibraryQuery(id=library))
        settings = detail.settings
        chunking = settings.chunking
        return ImportSource(
            url=RepositoryUrl.parse(detail.source_url),
            selection=PathSelection.of(settings.include_paths, settings.exclude_paths),
            tag_rules=TagRule.many([(r.pattern, r.tag) for r in settings.tag_rules]),
            chunking=ChunkingConfig(
                split_depth=chunking.split_level,
                min_chars=chunking.min_chars,
                max_chars=chunking.max_chars,
                chunker=chunking.chunker,
            ),
            title=detail.title,
            description=detail.description,
        )

    async def imported_versions(self, library: str) -> list[ImportedRef]:
        """Return the versions: kind, commit, origin and whether it is the pinned default.

        Args:
            library: The library ID.

        Returns:
            The library's versions.
        """
        detail = await self.get_library(GetLibraryQuery(id=library))
        return [
            ImportedRef(
                ref=v.ref,
                kind=RefKind(v.kind.value),
                commit_sha=v.commit_sha,
                origin=VersionOrigin(v.origin.value),
                pinned=detail.default_pinned and v.is_default,
            )
            for v in detail.versions
        ]
