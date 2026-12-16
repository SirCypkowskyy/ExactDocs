"""Retrieval names the manifest a ref serves, through the catalog."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from exactdocs.bootstrap.bridges.constants import STATUSES
from exactdocs.catalog.dtos import GetActiveManifestQuery, GetManifestStatesQuery
from exactdocs.catalog.ports.driving import GetActiveManifest, GetManifestStates
from exactdocs.retrieval.models import DocTarget, ManifestStatus
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogActiveManifests:
    """Implements ``retrieval.ports.driven.ActiveManifests`` using the catalog."""

    get_active_manifest: GetActiveManifest
    """The catalog's resolution of a ref to the manifest it serves."""
    get_manifest_states: GetManifestStates
    """The catalog's states of manifests, by ID."""

    async def active_id(self, target: DocTarget) -> str | None:
        """Return the manifest the catalog serves for this version, or ``None`` when it has none.

        Args:
            target: The library version.

        Returns:
            The manifest ID, or ``None``.
        """
        try:
            found = await self.get_active_manifest(
                GetActiveManifestQuery(library=target.library, ref=target.version)
            )
        except NotFoundError:
            return None
        return found.manifest_id

    async def statuses(self, manifest_ids: Collection[str]) -> Mapping[str, ManifestStatus]:
        """Ask the catalog; IDs it does not know are left out.

        Args:
            manifest_ids: The manifests.

        Returns:
            Each known manifest's status.
        """
        found = await self.get_manifest_states(
            GetManifestStatesQuery(manifest_ids=list(manifest_ids))
        )
        return {i: STATUSES.get(state, ManifestStatus.OTHER) for i, state in found.states.items()}
