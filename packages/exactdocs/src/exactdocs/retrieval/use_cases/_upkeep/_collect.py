"""Collect the chunk rows of manifests the catalog no longer knows."""

from dataclasses import dataclass, field
from datetime import timedelta

from exactdocs.retrieval.dtos import CollectChunksCommand, RemovedChunks
from exactdocs.retrieval.ports.driven import (
    ActiveManifests,
    AgentAnswerCache,
    ChunkRepository,
    HypotheticalAnswerCache,
)
from exactdocs.retrieval.use_cases._caches import NoAgentAnswerCache, NoHypothesisCache
from exactdocs.retrieval.use_cases._external import ExternalIndexes
from exactdocs.retrieval.use_cases._search import PruneHypothesesUseCase
from exactdocs.retrieval.use_cases._upkeep._removals import confirmed_removals, remove_manifests
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class CollectChunksUseCase:
    """Implements ``ports.driving.CollectChunks``.

    Also prunes HyDE's cache (``PruneHypothesesUseCase``), as the server does once a day.
    """

    manifests: ActiveManifests
    """What the catalog says about the manifests."""
    chunks: ChunkRepository
    """Finds and deletes the chunk rows and unused sets."""
    clock: Clock
    """The time, for the grace period."""
    hypotheses: HypotheticalAnswerCache = field(default_factory=NoHypothesisCache)
    """HyDE's cached answers: those of a removed manifest go with its chunks."""
    answers: AgentAnswerCache = field(default_factory=NoAgentAnswerCache)
    """The agentic answer cache: the answers of a removed manifest go with its chunks."""
    external: ExternalIndexes | None = None
    """The external backends: a removed manifest is deleted from them first."""
    prune: PruneHypothesesUseCase | None = None
    """Prunes HyDE's cache by age and model; without it the cache is not pruned here."""

    async def __call__(self, command: CollectChunksCommand) -> RemovedChunks:
        """Run after the catalog's collection: its superseded manifests are gone, so are ours.

        Args:
            command: The grace period.

        Returns:
            What was deleted.
        """
        now = self.clock.now()
        cutoff = now - timedelta(seconds=command.grace_seconds)
        candidates = await self.chunks.find_manifests(
            manifest_id=None, library=None, indexed_before=cutoff
        )
        doomed = await confirmed_removals(self.manifests, candidates, now=now, pending_too=False)
        removed = await remove_manifests(
            self.chunks, self.hypotheses, doomed, self.answers, self.external
        )
        if self.prune is not None:
            await self.prune()
        return removed
