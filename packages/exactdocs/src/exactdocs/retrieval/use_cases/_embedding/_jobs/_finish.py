"""Activate a space once it covers every version, and retire the older ones."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.dtos import FinishedEmbeddingOut, FinishEmbeddingCommand
from exactdocs.retrieval.errors import UnknownEmbeddingSpaceError
from exactdocs.retrieval.models import EmbeddingSpace, EmbeddingSpaceId, SpaceState
from exactdocs.retrieval.use_cases._embedding._runs import EmbeddingRuns
from exactdocs.retrieval.use_cases._embedding._spaces import current_space


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishEmbeddingUseCase:
    """Implements ``ports.driving.FinishEmbedding``."""

    runs: EmbeddingRuns
    """The embedding model and its spaces."""

    async def __call__(self, command: FinishEmbeddingCommand) -> FinishedEmbeddingOut:
        """Activate the configured model's space once it covers every version; retire older ones.

        Until then the older spaces stay (a search of a version the new space does not cover
        answers BM25 meanwhile); afterwards their vectors are dropped.

        Args:
            command: The space a job embedded into.

        Returns:
            Its state, and the spaces retired now.

        Raises:
            UnknownEmbeddingSpaceError: No space has this ID.
        """
        runs = self.runs
        vectors = runs.store()
        async with runs.lock:
            spaces = await vectors.spaces()
            space = next((s for s in spaces if s.id == command.space_id), None)
            if space is None:
                raise UnknownEmbeddingSpaceError(command.space_id)
            configured = await runs.configured()
            current = None if configured is None else current_space(configured.target, spaces)
            if current is None or current.id != space.id:
                return self._finished(space, [])  # another model is configured now: not this one's
            if space.state is SpaceState.BUILDING:
                for version in await runs.active_versions():
                    if not await runs.covers(space, version.manifest_id):
                        return self._finished(space, [])
                space = await vectors.activate_space(space.id, runs.clock.now())
            # Every other space, newer ones too: a model switched to and then away from (A, B,
            # back to A) leaves a half-filled space that no configured model will finish.
            retired = [
                s.id for s in spaces if s.id != space.id and s.state is not SpaceState.RETIRED
            ]
            for space_id in retired:
                await vectors.retire_space(space_id)
        return self._finished(space, retired)

    @staticmethod
    def _finished(
        space: EmbeddingSpace, retired: Sequence[EmbeddingSpaceId]
    ) -> FinishedEmbeddingOut:
        """Describe a space after ``FinishEmbedding``.

        Args:
            space: The space.
            retired: The spaces retired now.

        Returns:
            The DTO.
        """
        return FinishedEmbeddingOut(space_id=space.id, state=space.state, retired=list(retired))
