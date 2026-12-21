"""The cache of hypothetical answers over a read-only database."""

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.retrieval.adapters.driven.memory._caches._hypotheses import InMemoryHypothesisCache
from exactdocs.retrieval.models import HydeKey
from exactdocs.retrieval.ports.driven import HypotheticalAnswerCache


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadOnlyHypothesisCache:
    """Implements ``ports.driven.HypotheticalAnswerCache`` over a read-only database.

    A stdio MCP process (``serve --stdio``) reads the shared answers and keeps its own in memory.
    """

    shared: HypotheticalAnswerCache
    """The instance's ``retrieval_hyde_answers``, read only."""
    local: InMemoryHypothesisCache = field(default_factory=InMemoryHypothesisCache)
    """What this process wrote."""

    async def get(self, key: HydeKey) -> str | None:
        """Read this process's answer, else the shared one.

        Args:
            key: The query, the manifest and the model.

        Returns:
            The answer, or ``None``.
        """
        return await self.local.get(key) or await self.shared.get(key)

    async def put(self, key: HydeKey, answer: str, at: datetime) -> None:
        """Keep an answer in this process.

        Args:
            key: The query, the manifest and the model.
            answer: The hypothetical answer.
            at: When it was written.
        """
        await self.local.put(key, answer, at)

    async def forget(self, manifest_ids: Collection[str]) -> int:
        """Delete this process's answers of these manifests (the shared ones are not ours).

        Args:
            manifest_ids: The manifests.

        Returns:
            How many answers were deleted.
        """
        return await self.local.forget(manifest_ids)

    async def prune(self, written_before: datetime, keep_models: Collection[str]) -> int:
        """Prune this process's answers (the server's collection prunes the shared ones).

        Args:
            written_before: The TTL's cutoff.
            keep_models: The models still configured.

        Returns:
            How many answers were deleted.
        """
        return await self.local.prune(written_before, keep_models)
