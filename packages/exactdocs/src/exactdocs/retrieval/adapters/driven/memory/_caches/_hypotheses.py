"""The cache of hypothetical answers (HyDE), as a bounded dictionary."""

from collections import OrderedDict
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from exactdocs.retrieval.constants._modes import HYDE_MEMORY_CACHE_SIZE
from exactdocs.retrieval.models import HydeKey


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryHypothesisCache:
    """Implements ``ports.driven.HypotheticalAnswerCache`` with a bounded dictionary (LRU)."""

    max_entries: int = HYDE_MEMORY_CACHE_SIZE
    """The most answers kept; the least recently used goes first."""
    answers: OrderedDict[HydeKey, str] = field(default_factory=OrderedDict)
    """Each answer by its key, least recently used first."""
    written: dict[HydeKey, datetime] = field(default_factory=dict)
    """When each answer was written."""

    async def get(self, key: HydeKey) -> str | None:
        """Read a stored answer (it becomes the most recently used).

        Args:
            key: The query, the manifest and the model.

        Returns:
            The answer, or ``None``.
        """
        answer = self.answers.get(key)
        if answer is not None:
            self.answers.move_to_end(key)
        return answer

    async def put(self, key: HydeKey, answer: str, at: datetime) -> None:
        """Store an answer; past ``max_entries`` the least recently used one is dropped.

        Args:
            key: The query, the manifest and the model.
            answer: The hypothetical answer.
            at: When it was written.
        """
        self.answers[key] = answer
        self.answers.move_to_end(key)
        self.written[key] = at
        while len(self.answers) > self.max_entries:
            oldest, _ = self.answers.popitem(last=False)
            self.written.pop(oldest, None)

    async def forget(self, manifest_ids: Collection[str]) -> int:
        """Delete the answers of these manifests.

        Args:
            manifest_ids: The manifests.

        Returns:
            How many answers were deleted.
        """
        doomed = set(manifest_ids)
        return self._drop([key for key in self.answers if key.manifest_id in doomed])

    async def prune(self, written_before: datetime, keep_models: Collection[str]) -> int:
        """Delete the answers written before a time, and those of models not kept.

        Args:
            written_before: The TTL's cutoff.
            keep_models: The models still configured.

        Returns:
            How many answers were deleted.
        """
        kept = set(keep_models)
        return self._drop(
            [
                key
                for key in self.answers
                if key.model not in kept or self.written[key] < written_before
            ]
        )

    def _drop(self, keys: Sequence[HydeKey]) -> int:
        """Delete answers.

        Args:
            keys: Their keys.

        Returns:
            How many were deleted.
        """
        for key in keys:
            del self.answers[key]
            self.written.pop(key, None)
        return len(keys)
