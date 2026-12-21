"""Look up the states of manifests by ID."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetManifestStatesQuery, ManifestStates
from exactdocs.catalog.models import ManifestId
from exactdocs.catalog.ports.driven import ManifestRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class GetManifestStatesUseCase:
    """Implements ``ports.driving.GetManifestStates``."""

    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""

    async def __call__(self, query: GetManifestStatesQuery) -> ManifestStates:
        """Look each ID up; unknown ones are left out.

        Args:
            query: The manifest IDs.

        Returns:
            The state of each manifest found.
        """
        found = await self.manifests.get_many(
            [ManifestId(i) for i in dict.fromkeys(query.manifest_ids)]
        )
        return ManifestStates(states={i: m.state for i, m in found.items()})
