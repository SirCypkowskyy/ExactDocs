"""Re-tag a manifest from its library's manual tags as they are now."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ApplyManualTagsCommand, RetaggedManifest
from exactdocs.catalog.errors import ManifestNotFoundError
from exactdocs.catalog.models import ManifestId
from exactdocs.catalog.ports.driven import ManifestRepository
from exactdocs.catalog.use_cases._tags._tagger import ManualTagger


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplyManualTagsUseCase:
    """Implements ``ports.driving.ApplyManualTags``."""

    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    tagger: ManualTagger
    """Re-tags manifests from their library's manual tags."""

    async def __call__(self, command: ApplyManualTagsCommand) -> RetaggedManifest:
        """Re-tag the manifest from its library's manual tags as they are now.

        Args:
            command: The manifest.

        Returns:
            Its articles whose tags changed.

        Raises:
            ManifestNotFoundError: No manifest has this ID.
        """
        manifest = await self.manifests.get(ManifestId(command.manifest_id))
        if manifest is None:
            raise ManifestNotFoundError(command.manifest_id)
        by_path = await self.tagger.repository.get_manual_tags(manifest.library)
        return await self.tagger.apply(manifest, by_path)
