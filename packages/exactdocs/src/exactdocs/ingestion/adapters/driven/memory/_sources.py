"""``InMemoryLibrarySources``: what the catalog says about libraries."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from exactdocs.ingestion.models import GitRename, ImportedRef, ImportSource
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryLibrarySources:
    """Implements ``ports.driven.LibrarySources``. For tests."""

    sources: dict[str, ImportSource] = field(default_factory=dict)
    """Each library's source, by library ID."""
    versions: dict[str, list[ImportedRef]] = field(default_factory=dict)
    """Each library's imported versions, by library ID."""
    renames: dict[tuple[str, str], list[GitRename]] = field(default_factory=dict)
    """Each version's rename map, by (library ID, ref)."""

    async def renames_of(self, library: str, ref: str) -> Sequence[GitRename]:
        """Return the rename map of the version (empty when it has none).

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            The renames.
        """
        return self.renames.get((library, ref), [])

    async def imported_versions(self, library: str) -> Sequence[ImportedRef]:
        """Return the library's versions; raises ``NotFoundError`` if unknown.

        Args:
            library: The library ID.

        Returns:
            The versions.
        """
        await self.get(library)
        return self.versions.get(library, [])

    async def get(self, library: str) -> ImportSource:
        """Return the library's source; raises ``NotFoundError`` for an unknown library.

        Args:
            library: The library ID.

        Returns:
            The source.

        Raises:
            NotFoundError: The library has no source.
        """
        if library not in self.sources:
            message = f"library {library!r} not found"
            raise NotFoundError(message)
        return self.sources[library]
