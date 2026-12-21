"""Per space, the versions and chunks that have vectors."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import EmbeddingProgressOut, EmbeddingSpaceProgressOut
from exactdocs.retrieval.models import SpaceState, VectorCoverage
from exactdocs.retrieval.use_cases._embedding._runs import EmbeddingRuns


@dataclass(frozen=True, slots=True, kw_only=True)
class GetEmbeddingProgressUseCase:
    """Implements ``ports.driving.GetEmbeddingProgress``."""

    runs: EmbeddingRuns
    """The embedding model and its spaces."""

    async def __call__(self) -> EmbeddingProgressOut:
        """Count, per space that is not retired, the versions and chunks it has vectors for.

        Returns:
            The configured model and the spaces, oldest first; no space without a vector store.
        """
        configured = await self.runs.configured()
        model = None if configured is None else str(configured.ref)
        if self.runs.vectors is None:
            return EmbeddingProgressOut(model=model, spaces=[])
        store = self.runs.store()
        spaces = [s for s in await store.spaces() if s.state is not SpaceState.RETIRED]
        current = None if configured is None else await self.runs.space(configured.target)
        versions = await self.runs.active_versions() if spaces else []
        progress: list[EmbeddingSpaceProgressOut] = []
        manifests = [v.manifest_id for v in versions]
        empty = VectorCoverage(chunks=0, embedded=0)
        for space in spaces:
            per_manifest = await store.coverage_many(space.id, manifests)  # one query per space
            covered = [per_manifest.get(m, empty) for m in manifests]
            progress.append(
                EmbeddingSpaceProgressOut(
                    id=space.id,
                    profile_kind=space.spec.profile_kind,
                    model=space.spec.model,
                    dimensions=space.spec.dimensions,
                    state=space.state,
                    current=current is not None and current.id == space.id,
                    created_at=space.created_at,
                    activated_at=space.activated_at,
                    versions=len(versions),
                    versions_embedded=sum(c.complete for c in covered),
                    chunks=sum(c.chunks for c in covered),
                    chunks_embedded=sum(min(c.embedded, c.chunks) for c in covered),
                )
            )
        return EmbeddingProgressOut(model=model, spaces=progress)
