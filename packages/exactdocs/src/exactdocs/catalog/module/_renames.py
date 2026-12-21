"""``RenamePorts``: the use cases that follow, list and replace the renames of a version."""

from dataclasses import dataclass
from typing import Self

from exactdocs.catalog.ports.driven import (
    AccessPolicy,
    ArticleTitleFinder,
    LibraryRepository,
    ManifestRepository,
)
from exactdocs.catalog.ports.driving import ListRenames, ReplaceRenames, ResolveRenamedPath
from exactdocs.catalog.use_cases import (
    ListRenamesUseCase,
    ManualTagger,
    ReplaceRenamesUseCase,
    ResolveRenamedPathUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RenamePorts:
    """Renames, the ports of ``CatalogModule`` with the same names."""

    resolve_renamed_path: ResolveRenamedPath
    """Follow a path across the renames git detected when the version was imported."""
    list_renames: ListRenames
    """List every rename stored with a version (same errors as ``ResolveRenamedPath``)."""
    replace_renames: ReplaceRenames
    """Replace the rename map of a version's active manifest and re-tag from the new map."""

    @classmethod
    def build(
        cls,
        *,
        repository: LibraryRepository,
        manifests: ManifestRepository,
        titles: ArticleTitleFinder,
        access: AccessPolicy,
        tagger: ManualTagger,
    ) -> Self:
        """Build the rename use cases.

        Args:
            repository: Stores the libraries and their versions.
            manifests: Stores the manifests with their renames.
            titles: Confirms a path followed across versions.
            access: Library roles: what the caller may do with a library.
            tagger: Re-tags a manifest from its new rename map.

        Returns:
            The rename use cases.
        """
        return cls(
            resolve_renamed_path=ResolveRenamedPathUseCase(
                repository=repository,
                manifests=manifests,
                titles=titles,
                access=access,
            ),
            list_renames=ListRenamesUseCase(
                repository=repository, manifests=manifests, access=access
            ),
            replace_renames=ReplaceRenamesUseCase(
                repository=repository, manifests=manifests, tagger=tagger
            ),
        )
