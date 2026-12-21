"""The cache of agentic answers, as a bounded dictionary."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.retrieval.adapters.driven.memory._caches._answer_keys import (
    AnswerKey,
    answer_key,
    same_scope,
)
from exactdocs.retrieval.constants._cache import AGENT_CACHE_MEMORY_SIZE, AGENT_CACHE_PER_SCOPE
from exactdocs.retrieval.models import AgentCacheScope, CachedAgentAnswer


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryAgentAnswerCache:
    """Implements ``ports.driven.AgentAnswerCache`` with a bounded dictionary (oldest go first)."""

    max_entries: int = AGENT_CACHE_MEMORY_SIZE
    """The most answers kept in all."""
    per_scope: int = AGENT_CACHE_PER_SCOPE
    """The most answers kept per scope."""
    answers: dict[AnswerKey, CachedAgentAnswer] = field(default_factory=dict)
    """The newest answer for each scope and question."""

    async def scoped(self, scope: AgentCacheScope) -> Sequence[CachedAgentAnswer]:
        """Read every answer of a scope.

        Args:
            scope: The scope.

        Returns:
            Its answers, newest first.
        """
        found = [a for a in self.answers.values() if same_scope(a.scope, scope)]
        return sorted(found, key=lambda a: a.retention_key, reverse=True)[: self.per_scope]

    async def put(self, answer: CachedAgentAnswer) -> None:
        """Keep the newer answer, replace exact ties and trim the scope and total.

        Args:
            answer: The answer.
        """
        key = answer_key(answer)
        previous = self.answers.get(key)
        if previous is not None and previous.retention_key > answer.retention_key:
            return
        self.answers[key] = answer
        scoped = [a for a in self.answers.values() if same_scope(a.scope, answer.scope)]
        if len(scoped) > self.per_scope:
            oldest = min(scoped, key=lambda a: a.retention_key)
            del self.answers[answer_key(oldest)]
        if len(self.answers) > self.max_entries:
            oldest_key = min(self.answers, key=lambda k: (self.answers[k].retention_key, k))
            del self.answers[oldest_key]

    async def forget(self, manifest_ids: Collection[str]) -> int:
        """Delete the answers of these manifests.

        Args:
            manifest_ids: The manifests.

        Returns:
            How many answers were deleted.
        """
        doomed = set(manifest_ids)
        return self._drop([k for k, a in self.answers.items() if a.scope.manifest_id in doomed])

    async def forget_library(self, library: str) -> int:
        """Delete a library's answers.

        Args:
            library: The library, any letter case.

        Returns:
            How many answers were deleted.
        """
        folded = library.casefold()
        return self._drop([k for k, a in self.answers.items() if a.scope.library == folded])

    async def prune(
        self, written_before: datetime, keep_models: Collection[str], keep_similarity: str
    ) -> int:
        """Delete answers past the TTL, of models not kept, or of another similarity space.

        Args:
            written_before: The TTL's cutoff.
            keep_models: The models still configured.
            keep_similarity: The space questions are compared in now.

        Returns:
            How many answers were deleted.
        """
        kept = set(keep_models)
        return self._drop(
            [
                k
                for k, a in self.answers.items()
                if a.created_at < written_before
                or a.scope.model not in kept
                or a.scope.similarity != keep_similarity
            ]
        )

    def _drop(self, keys: Sequence[AnswerKey]) -> int:
        """Delete answers.

        Args:
            keys: Their keys.

        Returns:
            How many were deleted.
        """
        for key in keys:
            del self.answers[key]
        return len(keys)
