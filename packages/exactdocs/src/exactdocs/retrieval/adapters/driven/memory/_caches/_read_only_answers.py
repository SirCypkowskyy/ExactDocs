"""The cache of agentic answers over a read-only database."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.retrieval.adapters.driven.memory._caches._answers import InMemoryAgentAnswerCache
from exactdocs.retrieval.models import AgentCacheScope, CachedAgentAnswer
from exactdocs.retrieval.ports.driven import AgentAnswerCache


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadOnlyAgentAnswerCache:
    """Implements ``ports.driven.AgentAnswerCache`` over a read-only database.

    A stdio MCP process (``serve --stdio``) reads the shared answers and keeps its own in memory.
    """

    shared: AgentAnswerCache
    """The instance's ``retrieval_agentic_answers``, read only."""
    local: InMemoryAgentAnswerCache = field(default_factory=InMemoryAgentAnswerCache)
    """What this process stored."""

    async def scoped(self, scope: AgentCacheScope) -> Sequence[CachedAgentAnswer]:
        """Merge the local and shared answers before limiting the scope.

        Args:
            scope: The scope.

        Returns:
            The newest answer per question, preferring local on an exact tie.
        """
        mine = await self.local.scoped(scope)
        shared = await self.shared.scoped(scope)
        # Stable sorting puts the local copy first for an identical timestamp and hash.
        ranked = sorted([*mine, *shared], key=lambda a: a.retention_key, reverse=True)
        unique: dict[str, CachedAgentAnswer] = {}
        for answer in ranked:
            if len(unique) >= self.local.per_scope:
                break
            unique.setdefault(answer.question.question_hash, answer)
        return list(unique.values())

    async def put(self, answer: CachedAgentAnswer) -> None:
        """Keep an answer in this process.

        Args:
            answer: The answer.
        """
        await self.local.put(answer)

    async def forget(self, manifest_ids: Collection[str]) -> int:
        """Delete this process's answers of these manifests (the shared ones are not ours).

        Args:
            manifest_ids: The manifests.

        Returns:
            How many answers were deleted.
        """
        return await self.local.forget(manifest_ids)

    async def forget_library(self, library: str) -> int:
        """Delete this process's answers of a library.

        Args:
            library: The library.

        Returns:
            How many answers were deleted.
        """
        return await self.local.forget_library(library)

    async def prune(
        self, written_before: datetime, keep_models: Collection[str], keep_similarity: str
    ) -> int:
        """Prune this process's answers (the server prunes the shared ones).

        Args:
            written_before: The TTL's cutoff.
            keep_models: The models still configured.
            keep_similarity: The space questions are compared in now.

        Returns:
            How many answers were deleted.
        """
        return await self.local.prune(written_before, keep_models, keep_similarity)
