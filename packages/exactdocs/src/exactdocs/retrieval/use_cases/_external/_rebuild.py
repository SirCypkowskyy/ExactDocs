"""Write the stored chunks to the external backends again."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import ExternalIndexScope, RebuiltVersionsOut
from exactdocs.retrieval.use_cases._search import ExternalIndexes


@dataclass(frozen=True, slots=True, kw_only=True)
class RebuildExternalIndexesUseCase:
    """Implements ``ports.driving.RebuildExternalIndexes``."""

    external: ExternalIndexes
    """Writes the backends from the stored chunks."""

    async def __call__(self, scope: ExternalIndexScope) -> RebuiltVersionsOut:
        """Write the versions in scope to every external backend again.

        Args:
            scope: Which versions.

        Returns:
            What was written.
        """
        rebuilt = await self.external.rebuild(scope.library, scope.version)
        return RebuiltVersionsOut.from_model(rebuilt, self.external.kinds)
