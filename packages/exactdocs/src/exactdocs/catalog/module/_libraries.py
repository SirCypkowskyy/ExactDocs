"""``LibraryPorts``: the use cases that list, create, change and remove libraries."""

from dataclasses import dataclass
from typing import Self

from exactdocs.catalog.ports.driven import (
    AccessPolicy,
    ArticleCounts,
    LibraryRepository,
    ManifestRepository,
)
from exactdocs.catalog.ports.driving import (
    CreateLibrary,
    DiscardLibrary,
    GetLibrary,
    IsLibraryIdTaken,
    ListLibraries,
    RemoveLibrary,
    SetLibrarySettings,
    UpdateLibrary,
)
from exactdocs.catalog.use_cases import (
    CreateLibraryUseCase,
    DiscardLibraryUseCase,
    GetLibraryUseCase,
    IsLibraryIdTakenUseCase,
    ListLibrariesUseCase,
    RemoveLibraryUseCase,
    SetLibrarySettingsUseCase,
    UpdateLibraryUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryPorts:
    """Libraries, the ports of ``CatalogModule`` with the same names."""

    list_libraries: ListLibraries
    """List a page of libraries and their indexed versions."""
    create_library: CreateLibrary
    """Add a library without versions."""
    discard_library: DiscardLibrary
    """Remove a library that has no versions yet (the undo of ``CreateLibrary``)."""
    is_library_id_taken: IsLibraryIdTaken
    """Probe a proposed ID for an authorized creator without granting read access."""
    get_library: GetLibrary
    """Fetch one library; raises ``LibraryNotFoundError`` when it is missing."""
    update_library: UpdateLibrary
    """Set a library's title and/or description by hand; later README imports keep them."""
    set_library_settings: SetLibrarySettings
    """Replace a library's paths and tag rules, and its chunking unless it is left out."""
    remove_library: RemoveLibrary
    """Remove a library with all its versions and manifests, in one transaction."""

    @classmethod
    def build(
        cls,
        *,
        repository: LibraryRepository,
        manifests: ManifestRepository,
        access: AccessPolicy,
        counts: ArticleCounts,
    ) -> Self:
        """Build the library use cases.

        Args:
            repository: Stores the libraries, their versions and settings.
            manifests: Stores the manifests a removed library takes with it.
            access: Library roles: what the caller may do with a library.
            counts: Counts the articles of the listed libraries' versions.

        Returns:
            The library use cases.
        """
        return cls(
            list_libraries=ListLibrariesUseCase(
                repository=repository, articles=counts, access=access
            ),
            create_library=CreateLibraryUseCase(repository=repository, access=access),
            discard_library=DiscardLibraryUseCase(repository=repository, access=access),
            is_library_id_taken=IsLibraryIdTakenUseCase(repository=repository, access=access),
            get_library=GetLibraryUseCase(repository=repository, access=access),
            update_library=UpdateLibraryUseCase(repository=repository, access=access),
            set_library_settings=SetLibrarySettingsUseCase(repository=repository, access=access),
            remove_library=RemoveLibraryUseCase(
                repository=repository, manifests=manifests, access=access
            ),
        )
