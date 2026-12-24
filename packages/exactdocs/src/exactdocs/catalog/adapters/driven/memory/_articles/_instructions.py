"""``InMemoryInstructionFiles``: the instruction files kept with a manifest."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.adapters.driven.memory._manifests import InMemoryManifestRepository
from exactdocs.catalog.models import ManifestId, ManifestInstruction


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryInstructionFiles:
    """Implements ``ports.driven.InstructionFileReader`` over an ``InMemoryManifestRepository``."""

    repository: InMemoryManifestRepository
    """Holds the manifests and the files kept with them."""

    async def list_instructions(self, manifest_id: ManifestId) -> Sequence[ManifestInstruction]:
        """Return the files kept with the manifest.

        Args:
            manifest_id: The manifest (any state).

        Returns:
            Its files, sorted by path; none for an unknown manifest.
        """
        found = self.repository.manifests.get(manifest_id)
        return tuple(sorted(found.instructions, key=lambda i: i.path)) if found else ()
