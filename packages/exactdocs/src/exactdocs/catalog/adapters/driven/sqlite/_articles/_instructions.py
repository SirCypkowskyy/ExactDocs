"""``SqliteInstructionFiles``: the instruction files kept with a manifest."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._tables import manifest_instructions
from exactdocs.catalog.models import ManifestId, ManifestInstruction


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteInstructionFiles:
    """Implements ``ports.driven.InstructionFileReader`` on ``catalog_manifest_instructions``."""

    engine: AsyncEngine
    """The database."""

    async def list_instructions(self, manifest_id: ManifestId) -> Sequence[ManifestInstruction]:
        """Return the instruction files kept with the manifest, sorted by path.

        Args:
            manifest_id: The manifest (any state).

        Returns:
            Its files; none for an unknown manifest.
        """
        async with self.engine.connect() as connection:
            rows = await connection.execute(
                select(manifest_instructions.c.path, manifest_instructions.c.content)
                .where(manifest_instructions.c.manifest_id == manifest_id)
                .order_by(manifest_instructions.c.path)
            )
            return tuple(ManifestInstruction(path=r.path, content=r.content) for r in rows)
