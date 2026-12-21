"""Read the instruction files kept with a manifest."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import GetInstructionFilesQuery, InstructionFileOut, InstructionFiles
from exactdocs.catalog.models import ManifestId
from exactdocs.catalog.ports.driven import InstructionFileReader


@dataclass(frozen=True, slots=True, kw_only=True)
class GetInstructionFilesUseCase:
    """Implements ``ports.driving.GetInstructionFiles``."""

    reader: InstructionFileReader
    """Reads the manifest's instruction files."""

    async def __call__(self, query: GetInstructionFilesQuery) -> InstructionFiles:
        """Read the files kept with the manifest.

        Args:
            query: The manifest.

        Returns:
            Its files, sorted by path; none for an unknown manifest.
        """
        found = await self.reader.list_instructions(ManifestId(query.manifest_id))
        return InstructionFiles(
            files=[
                InstructionFileOut(path=f.path, content=f.content)
                for f in sorted(found, key=lambda f: f.path)
            ]
        )
