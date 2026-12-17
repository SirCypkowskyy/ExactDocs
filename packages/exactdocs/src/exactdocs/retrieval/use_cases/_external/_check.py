"""Compare the external backends with the stored chunks."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import ExternalIndexScope, IndexDriftOut
from exactdocs.retrieval.use_cases._search import ExternalIndexes


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckExternalIndexesUseCase:
    """Implements ``ports.driving.CheckExternalIndexes``."""

    external: ExternalIndexes
    """Compares the backends with the stored chunks."""

    async def __call__(self, scope: ExternalIndexScope) -> IndexDriftOut:
        """Compare every external backend with the stored chunks of the versions in scope.

        Args:
            scope: Which versions.

        Returns:
            What drifted.
        """
        return IndexDriftOut.from_model(await self.external.drift(scope.library, scope.version))
