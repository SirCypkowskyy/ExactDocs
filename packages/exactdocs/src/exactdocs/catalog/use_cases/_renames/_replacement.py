"""Store a new rename map with the active manifest, and let manual tags follow it."""

from dataclasses import dataclass, replace

from exactdocs.catalog.dtos import RenamesReplaced, ReplaceRenamesCommand
from exactdocs.catalog.errors import LibraryNotFoundError, VersionNotFoundError
from exactdocs.catalog.models import LibraryId, ManifestRename, VersionRef
from exactdocs.catalog.ports.driven import LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._renames._chains import renamed_from
from exactdocs.catalog.use_cases._tags._tagger import ManualTagger


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplaceRenamesUseCase:
    """Implements ``ports.driving.ReplaceRenames``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    tagger: ManualTagger
    """Re-tags manifests from their library's manual tags."""

    async def __call__(self, command: ReplaceRenamesCommand) -> RenamesReplaced:
        """Store the new map with the active manifest, then let manual tags follow it.

        Tags reach an article through the maps of every version before it, so each pending and
        active manifest of the library is re-tagged, not only this one (``v1.5.0`` gets a tag
        through ``v1.4.0``'s new map too).

        Args:
            command: The version and its new rename map.

        Returns:
            The manifest and every manifest re-tagged.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
            VersionNotFoundError: The version has no active manifest.
        """
        library_id = LibraryId(command.library)
        if await self.repository.get(library_id) is None:
            raise LibraryNotFoundError(command.library)
        manifest = await self.manifests.get_active(library_id, VersionRef(command.ref))
        if manifest is None:
            raise VersionNotFoundError(str(library_id), command.ref)
        # Checked as the manifest would be stored with it, before anything is written: a tag's
        # own renames (SelfRenameError), a rename of another version than the link
        # (RenameLinkMismatchError).
        checked = replace(
            manifest,
            renames=tuple(
                ManifestRename(
                    from_ref=VersionRef(r.from_ref),
                    old_path=r.old_path,
                    new_path=r.new_path,
                    similarity=r.similarity,
                )
                for r in command.renames
            ),
            renamed_from=renamed_from(command.renamed_from, command.renames),
        )
        await self.manifests.replace_renames(
            manifest.id, checked.renames, renamed_from=checked.renamed_from
        )
        by_path = await self.repository.get_manual_tags(library_id)
        retagged = [
            await self.tagger.apply(live, by_path)
            for live in await self.manifests.list_live(library_id)
        ]
        return RenamesReplaced(
            manifest_id=manifest.id, retagged=[r for r in retagged if r.articles]
        )
