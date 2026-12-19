"""An agentic answer cache that keeps nothing."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime

from exactdocs.retrieval.models import AgentCacheScope, CachedAgentAnswer


@dataclass(frozen=True, slots=True, kw_only=True)
class NoAgentAnswerCache:
    """Implements ``ports.driven.AgentAnswerCache`` for a build that keeps none."""

    async def scoped(self, scope: AgentCacheScope) -> Sequence[CachedAgentAnswer]:
        """Find nothing.

        Args:
            scope: The scope.

        Returns:
            Nothing.
        """
        del scope
        return ()

    async def put(self, answer: CachedAgentAnswer) -> None:
        """Keep nothing.

        Args:
            answer: The answer.
        """
        del answer

    async def forget(self, manifest_ids: Collection[str]) -> int:
        """Delete nothing.

        Args:
            manifest_ids: The manifests.

        Returns:
            0.
        """
        del manifest_ids
        return 0

    async def forget_library(self, library: str) -> int:
        """Delete nothing.

        Args:
            library: The library.

        Returns:
            0.
        """
        del library
        return 0

    async def prune(
        self, written_before: datetime, keep_models: Collection[str], keep_similarity: str
    ) -> int:
        """Delete nothing.

        Args:
            written_before: The cutoff.
            keep_models: The models kept.
            keep_similarity: The space kept.

        Returns:
            0.
        """
        del written_before, keep_models, keep_similarity
        return 0
