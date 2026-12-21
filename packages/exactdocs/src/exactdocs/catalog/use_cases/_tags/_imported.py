"""Write the tags an import gave a manifest's articles."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import RetaggedManifest, SetImportedTagsCommand
from exactdocs.catalog.errors import ManifestNotFoundError
from exactdocs.catalog.models import ImportedTags, ManifestId
from exactdocs.catalog.ports.driven import ImportedTagWriter, ManifestRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class SetImportedTagsUseCase:
    """Implements ``ports.driving.SetImportedTags``."""

    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    writer: ImportedTagWriter
    """Writes the imported tags of a manifest's articles."""

    async def __call__(self, command: SetImportedTagsCommand) -> RetaggedManifest:
        """Write the new imported tags; report every given article with every tag it carries.

        Args:
            command: The manifest and the new imported tags of some of its articles.

        Returns:
            Those articles with every tag they now carry.

        Raises:
            ManifestNotFoundError: No manifest has this ID.
        """
        manifest_id = ManifestId(command.manifest_id)
        if await self.manifests.get(manifest_id) is None:
            raise ManifestNotFoundError(command.manifest_id)
        tags = {
            a.path: ImportedTags(
                tags=tuple(dict.fromkeys(a.tags)),
                sources=None if a.tag_sources is None else a.tag_sources.to_model(),
            )
            for a in command.articles
        }
        touched = await self.writer.set_imported_tags(manifest_id, tags)
        return RetaggedManifest.of(command.manifest_id, touched)
