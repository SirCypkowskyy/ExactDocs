"""A hypothetical answer cache that keeps nothing."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from exactdocs.retrieval.models import HydeKey


@dataclass(frozen=True, slots=True, kw_only=True)
class NoHypothesisCache:
    """Implements ``ports.driven.HypotheticalAnswerCache`` for a build that keeps none."""

    async def get(self, key: HydeKey) -> str | None:
        """Find nothing.

        Args:
            key: The key.

        Returns:
            ``None``.
        """
        del key
        return None

    async def put(self, key: HydeKey, answer: str, at: datetime) -> None:
        """Keep nothing.

        Args:
            key: The key.
            answer: The answer.
            at: When it was written.
        """
        del key, answer, at

    async def forget(self, manifest_ids: Collection[str]) -> int:
        """Delete nothing.

        Args:
            manifest_ids: The manifests.

        Returns:
            0.
        """
        del manifest_ids
        return 0

    async def prune(self, written_before: datetime, keep_models: Collection[str]) -> int:
        """Delete nothing.

        Args:
            written_before: The cutoff.
            keep_models: The models kept.

        Returns:
            0.
        """
        del written_before, keep_models
        return 0
