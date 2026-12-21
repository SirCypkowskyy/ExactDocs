"""Store a path's manual tags and re-tag the library's manifests."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ManualTagsOut, SetManualTagsCommand
from exactdocs.catalog.errors import LibraryNotFoundError
from exactdocs.catalog.models import LibraryId, ManualTags
from exactdocs.catalog.ports.driven import LibraryRepository
from exactdocs.catalog.use_cases._tags._tagger import ManualTagger


@dataclass(frozen=True, slots=True, kw_only=True)
class SetManualTagsUseCase:
    """Implements ``ports.driving.SetManualTags``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    tagger: ManualTagger
    """Re-tags manifests from their library's manual tags."""

    async def __call__(self, command: SetManualTagsCommand) -> ManualTagsOut:
        """Store the path's tags, then re-tag every pending and active manifest of the library.

        Args:
            command: The library, the path and its tags.

        Returns:
            The path's tags and the manifests whose articles were re-tagged.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
        """
        library = await self.repository.get(LibraryId(command.library))
        if library is None:
            raise LibraryNotFoundError(command.library)
        tags = ManualTags.of(command.path, command.tags)
        await self.repository.set_manual_tags(library.id, tags)
        by_path = await self.repository.get_manual_tags(library.id)
        retagged = [
            await self.tagger.apply(manifest, by_path)
            for manifest in await self.tagger.manifests.list_live(library.id)
        ]
        return ManualTagsOut(
            library=str(library.id),
            path=tags.path,
            tags=list(tags.tags),
            retagged=[r for r in retagged if r.articles],
        )
