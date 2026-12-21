"""``TagPorts``: the use cases that count, set and apply the tags of a version's articles."""

from dataclasses import dataclass
from typing import Self

from exactdocs.catalog.ports.driven import (
    AccessPolicy,
    ImportedTagWriter,
    LibraryRepository,
    ManifestRepository,
)
from exactdocs.catalog.ports.driving import (
    ApplyManualTags,
    GetVersionTags,
    ListTags,
    SetImportedTags,
    SetManualTags,
)
from exactdocs.catalog.use_cases import (
    ApplyManualTagsUseCase,
    GetVersionTagsUseCase,
    ListTagsUseCase,
    ManualTagger,
    SetImportedTagsUseCase,
    SetManualTagsUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TagPorts:
    """Tags, the ports of ``CatalogModule`` with the same names."""

    list_tags: ListTags
    """Count the tags of a version's articles (default version without a ref), most used first."""
    set_manual_tags: SetManualTags
    """Set the tags a user gives an article path by hand, for every version of the library."""
    apply_manual_tags: ApplyManualTags
    """Give a manifest the manual tags its library has now (before it is activated)."""
    get_version_tags: GetVersionTags
    """Name a version's active manifest with each article's path, front matter and imported tags."""
    set_imported_tags: SetImportedTags
    """Replace the imported tags of articles of a manifest in one transaction (manual ones stay)."""

    @classmethod
    def build(
        cls,
        *,
        repository: LibraryRepository,
        manifests: ManifestRepository,
        access: AccessPolicy,
        imported_tags: ImportedTagWriter,
        tagger: ManualTagger,
    ) -> Self:
        """Build the tag use cases.

        Args:
            repository: Stores the libraries, their versions and manual tags.
            manifests: Stores the manifests with their articles' tags.
            access: Library roles: what the caller may do with a library.
            imported_tags: Rewrites the imported tags of stored manifests.
            tagger: Gives a manifest its library's manual tags.

        Returns:
            The tag use cases.
        """
        return cls(
            list_tags=ListTagsUseCase(repository=repository, manifests=manifests, access=access),
            set_manual_tags=SetManualTagsUseCase(repository=repository, tagger=tagger),
            apply_manual_tags=ApplyManualTagsUseCase(manifests=manifests, tagger=tagger),
            get_version_tags=GetVersionTagsUseCase(repository=repository, manifests=manifests),
            set_imported_tags=SetImportedTagsUseCase(manifests=manifests, writer=imported_tags),
        )
