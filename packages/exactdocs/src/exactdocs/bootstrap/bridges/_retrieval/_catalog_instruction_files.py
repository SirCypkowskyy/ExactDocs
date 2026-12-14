"""Retrieval reads a version's instruction files, through the catalog."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.dtos import GetInstructionFilesQuery
from exactdocs.catalog.ports.driving import GetInstructionFiles
from exactdocs.retrieval.models import InstructionFile


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogInstructionFiles:
    """Implements ``retrieval.ports.driven.InstructionFiles`` with the catalog (RET-08).

    The catalog keeps them per manifest, so the files are those of the one manifest searched.
    """

    get_instruction_files: GetInstructionFiles
    """The catalog's read of a manifest's instruction files."""

    async def of(self, manifest_id: str) -> Sequence[InstructionFile]:
        """Read the files kept with the manifest.

        Args:
            manifest_id: The searched version's manifest.

        Returns:
            Its files, sorted by path.
        """
        found = await self.get_instruction_files(GetInstructionFilesQuery(manifest_id=manifest_id))
        return [InstructionFile(path=f.path, content=f.content) for f in found.files]
