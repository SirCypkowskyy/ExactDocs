"""Plan a version's embedding: its space and the chunks it is missing."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import EmbeddingPlanOut, EmbedVersionCommand
from exactdocs.retrieval.models import EmbeddingSkip
from exactdocs.retrieval.ports.driven import SearchableVersions
from exactdocs.retrieval.use_cases._embedding._runs import EmbeddingRuns


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanEmbeddingUseCase:
    """Implements ``ports.driving.PlanEmbedding``."""

    runs: EmbeddingRuns
    """The embedding model and its spaces."""
    versions: SearchableVersions
    """Finds the version's active manifest."""

    async def __call__(self, command: EmbedVersionCommand) -> EmbeddingPlanOut:
        """Pick the version's space (creating it for a new model) and count what is missing.

        Args:
            command: The version.

        Returns:
            The plan; ``skipped`` when nothing of the version is to be sent.
        """
        configured = await self.runs.configured()
        if configured is None:
            return self._skipped(EmbeddingSkip.NO_MODEL)
        if not (await self.runs.providers.library_modes.ai_of(command.library)).enabled:
            return self._skipped(EmbeddingSkip.AI_OFF)
        if self.runs.vectors is None or not await self.runs.vectors.available():
            # No store, or its extension cannot be loaded (pgvector's `vector` not in the
            # PostgreSQL database): nothing could be stored, so nothing is sent.
            return self._skipped(EmbeddingSkip.VECTOR_STORE_UNAVAILABLE)
        version = await self.versions.find(command.library, command.ref)
        if version is None:
            return self._skipped(EmbeddingSkip.NO_VERSION)
        async with self.runs.lock:
            space = await self.runs.space(configured.target)
            created = space is None
            if space is None:
                dimensions = configured.target.dimensions
                if dimensions is None:
                    dimensions = await (await self.runs.model(configured)).dimensions()
                spec = configured.target.spec(dimensions)
                space = await self.runs.store().create_space(spec, self.runs.clock.now())
        # Each chunk once, as the batches embed it: not the manifest's rows, one per path (#431).
        missing = await self.runs.store().count_missing(space.id, version.manifest_id)
        return EmbeddingPlanOut(
            space_id=space.id,
            manifest_id=version.manifest_id,
            missing=missing,
            created=created,
            skipped=None,
        )

    @staticmethod
    def _skipped(reason: EmbeddingSkip) -> EmbeddingPlanOut:
        """Plan to send nothing.

        Args:
            reason: Why.

        Returns:
            The plan.
        """
        return EmbeddingPlanOut(
            space_id=None, manifest_id=None, missing=0, created=False, skipped=reason
        )
