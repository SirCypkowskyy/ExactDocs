"""The answer caches: HyDE's hypothetical answers and the agentic answers to similar questions."""

from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Protocol

from exactdocs.retrieval.models import AgentCacheScope, CachedAgentAnswer, HydeKey


class HypotheticalAnswerCache(Protocol):
    """HyDE's hypothetical answers by query, manifest and model (``retrieval_hyde_answers``).

    A repeated query of the same version with the same model reuses its answer instead of calling
    the LLM again. Keys hold a hash of the query, never its text.
    """

    async def get(self, key: HydeKey) -> str | None:
        """Read a stored answer.

        Args:
            key: The query, the manifest and the model.

        Returns:
            The answer, or ``None``.
        """
        ...

    async def put(self, key: HydeKey, answer: str, at: datetime) -> None:
        """Store an answer, replacing one stored under the same key.

        Args:
            key: The query, the manifest and the model.
            answer: The hypothetical answer.
            at: When it was written.
        """
        ...

    async def forget(self, manifest_ids: Collection[str]) -> int:
        """Delete the answers of manifests whose chunks were removed.

        Args:
            manifest_ids: The manifests.

        Returns:
            How many answers were deleted.
        """
        ...

    async def prune(self, written_before: datetime, keep_models: Collection[str]) -> int:
        """Delete the answers written before a time, and those of models no longer configured.

        Args:
            written_before: Answers written earlier are deleted (the TTL's cutoff).
            keep_models: The ``<profile>:<model>`` still configured; the others' are deleted.

        Returns:
            How many answers were deleted.
        """
        ...


class AgentAnswerCache(Protocol):
    """Agentic answers kept for similar questions (``retrieval_agentic_answers``, #100).

    Entries are grouped by scope (``AgentCacheScope``: manifest, model and a fingerprint of the
    filter and settings); a lookup reads one scope's entries and compares the questions itself.
    Questions are kept as HMACs and, with an embedding model, an embedding; never as text.
    """

    async def scoped(self, scope: AgentCacheScope) -> Sequence[CachedAgentAnswer]:
        """Read every answer of a scope.

        Args:
            scope: The scope.

        Returns:
            At most ``AGENT_CACHE_PER_SCOPE`` distinct questions, newest first. Equal
            timestamps sort by descending question hash.
        """
        ...

    async def put(self, answer: CachedAgentAnswer) -> None:
        """Replace the same question in this scope only if at least as recent.

        Past ``AGENT_CACHE_PER_SCOPE`` answers in the scope, the oldest go.

        Args:
            answer: The answer.
        """
        ...

    async def forget(self, manifest_ids: Collection[str]) -> int:
        """Delete the answers of manifests whose chunks were removed.

        Args:
            manifest_ids: The manifests.

        Returns:
            How many answers were deleted.
        """
        ...

    async def forget_library(self, library: str) -> int:
        """Delete a library's answers (its settings changed, or it was removed).

        Args:
            library: The library, any letter case.

        Returns:
            How many answers were deleted.
        """
        ...

    async def prune(
        self, written_before: datetime, keep_models: Collection[str], keep_similarity: str
    ) -> int:
        """Delete answers past the TTL, of models no longer configured, or of another space.

        Args:
            written_before: Answers written earlier are deleted (the TTL's cutoff).
            keep_models: The ``<profile>:<model>`` still configured; the others' are deleted.
            keep_similarity: The space questions are compared in now; the others' are deleted.

        Returns:
            How many answers were deleted.
        """
        ...
