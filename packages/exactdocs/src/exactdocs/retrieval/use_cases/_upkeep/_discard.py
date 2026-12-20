"""Delete the chunk rows of manifests the catalog holds as pending."""

from dataclasses import dataclass, field
from datetime import timedelta

from exactdocs.retrieval.dtos import DiscardPendingChunksCommand, RemovedChunks
from exactdocs.retrieval.ports.driven import (
    ActiveManifests,
    AgentAnswerCache,
    ChunkRepository,
    HypotheticalAnswerCache,
)
from exactdocs.retrieval.use_cases._caches import NoAgentAnswerCache, NoHypothesisCache
from exactdocs.retrieval.use_cases._external import ExternalIndexes
from exactdocs.retrieval.use_cases._upkeep._removals import confirmed_removals, remove_manifests
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscardPendingChunksUseCase:
    """Implements ``ports.driving.DiscardPendingChunks``."""

    manifests: ActiveManifests
    """What the catalog says about the manifests."""
    chunks: ChunkRepository
    """Finds and deletes the chunk rows."""
    clock: Clock
    """The time, for the grace period and ``older_than_seconds``."""
    hypotheses: HypotheticalAnswerCache = field(default_factory=NoHypothesisCache)
    """HyDE's cached answers: those of a removed manifest go with its chunks."""
    answers: AgentAnswerCache = field(default_factory=NoAgentAnswerCache)
    """The agentic answer cache: the answers of a removed manifest go with its chunks."""
    external: ExternalIndexes | None = None
    """The external backends: a removed manifest is deleted from them first."""

    async def __call__(self, command: DiscardPendingChunksCommand) -> RemovedChunks:
        """Delete rows of matching manifests the catalog holds as pending, or dropped long ago.

        Args:
            command: Which manifests: by ID, by library or by age.

        Returns:
            What was deleted.
        """
        now = self.clock.now()
        older = command.older_than_seconds
        candidates = await self.chunks.find_manifests(
            manifest_id=command.manifest_id,
            library=None if command.library is None else command.library.lower(),
            indexed_before=None if older is None else now - timedelta(seconds=older),
        )
        doomed = await confirmed_removals(self.manifests, candidates, now=now, pending_too=True)
        return await remove_manifests(
            self.chunks, self.hypotheses, doomed, self.answers, self.external
        )
