"""Plan what applying a sources file would change."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import PlanSourcesCommand, SourcesPlanOut
from exactdocs.ingestion.use_cases._sources._reader import SourcesReader


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanSourcesUseCase:
    """Implements ``ports.driving.PlanSources``."""

    reader: SourcesReader
    """Computes the plan."""

    async def __call__(self, command: PlanSourcesCommand) -> SourcesPlanOut:
        """Compare the file with the instance; only reads.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan.
        """
        return SourcesPlanOut.from_model(await self.reader.plan(command))
