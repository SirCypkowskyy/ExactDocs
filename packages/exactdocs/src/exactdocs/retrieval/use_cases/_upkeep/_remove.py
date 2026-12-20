"""Delete the chunk rows of manifests the catalog deleted."""

from dataclasses import dataclass, field

from exactdocs.retrieval.dtos import RemoveChunksCommand, RemovedChunks
from exactdocs.retrieval.ports.driven import (
    ActiveManifests,
    AgentAnswerCache,
    ChunkRepository,
    HypotheticalAnswerCache,
)
from exactdocs.retrieval.use_cases._caches import NoAgentAnswerCache, NoHypothesisCache
from exactdocs.retrieval.use_cases._external import ExternalIndexes
from exactdocs.retrieval.use_cases._upkeep._removals import remove_manifests


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveChunksUseCase:
    """Implements ``ports.driving.RemoveChunks``."""

    manifests: ActiveManifests
    """What the catalog still knows: those manifests are kept."""
    chunks: ChunkRepository
    """Deletes the chunk rows and unused sets."""
    hypotheses: HypotheticalAnswerCache = field(default_factory=NoHypothesisCache)
    """HyDE's cached answers: those of a removed manifest go with its chunks."""
    answers: AgentAnswerCache = field(default_factory=NoAgentAnswerCache)
    """The agentic answer cache: the answers of a removed manifest go with its chunks."""
    external: ExternalIndexes | None = None
    """The external backends: a removed manifest is deleted from them first."""

    async def __call__(self, command: RemoveChunksCommand) -> RemovedChunks:
        """Remove what the catalog has forgotten; keep every manifest it still knows.

        Args:
            command: The manifests the catalog deleted.

        Returns:
            What was deleted.
        """
        asked = list(dict.fromkeys(command.manifest_ids))
        known = await self.manifests.statuses(asked)
        gone = [i for i in asked if i not in known]
        return await remove_manifests(
            self.chunks, self.hypotheses, gone, self.answers, self.external
        )
