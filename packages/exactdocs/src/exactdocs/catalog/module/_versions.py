"""``VersionPorts``: the use cases that list, resolve, pin and remove a library's versions."""

from dataclasses import dataclass
from typing import Self

from exactdocs.catalog.ports.driven import (
    AccessPolicy,
    ArticleCounts,
    LibraryRepository,
    ManifestRepository,
)
from exactdocs.catalog.ports.driving import (
    ListVersions,
    PinDefaultVersion,
    RemoveVersion,
    ResolveVersion,
)
from exactdocs.catalog.use_cases import (
    ListVersionsUseCase,
    PinDefaultVersionUseCase,
    RemoveVersionUseCase,
    ResolveVersionUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class VersionPorts:
    """Versions, the ports of ``CatalogModule`` with the same names."""

    list_versions: ListVersions
    """Lists a library's versions, filtered and sorted."""
    resolve_version: ResolveVersion
    """Resolve a context7-style ID to the one version it names."""
    pin_default_version: PinDefaultVersion
    """Pin the library's default version to an imported one, or unpin it (LIB-10)."""
    remove_version: RemoveVersion
    """Remove a version: it and its manifests are gone at once, in one transaction."""

    @classmethod
    def build(
        cls,
        *,
        repository: LibraryRepository,
        manifests: ManifestRepository,
        access: AccessPolicy,
        counts: ArticleCounts,
    ) -> Self:
        """Build the version use cases.

        Args:
            repository: Stores the libraries and their versions.
            manifests: Stores the manifests a removed version takes with it.
            access: Library roles: what the caller may do with a library.
            counts: Counts the articles of the listed versions.

        Returns:
            The version use cases.
        """
        return cls(
            list_versions=ListVersionsUseCase(
                repository=repository, articles=counts, access=access
            ),
            resolve_version=ResolveVersionUseCase(repository=repository, access=access),
            pin_default_version=PinDefaultVersionUseCase(repository=repository, access=access),
            remove_version=RemoveVersionUseCase(
                repository=repository, manifests=manifests, access=access
            ),
        )
