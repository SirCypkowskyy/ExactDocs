"""Open the embedding space of a model spec, or reuse the one that exists."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import EmbeddingSpaceOut, OpenEmbeddingSpaceCommand
from exactdocs.retrieval.errors import VectorStoreUnavailableError
from exactdocs.retrieval.models import EmbeddingSpec, SpaceState
from exactdocs.retrieval.ports.driven import VectorIndex
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenEmbeddingSpaceUseCase:
    """Implements ``ports.driving.OpenEmbeddingSpace``."""

    vectors: VectorIndex | None
    """The vector store; ``None`` when this instance has none."""
    clock: Clock
    """Stamps a new space."""

    async def __call__(self, command: OpenEmbeddingSpaceCommand) -> EmbeddingSpaceOut:
        """Return the newest space of exactly this spec that is not retired, or create one.

        Changing only the endpoint of a model keeps its space; changing the model, its
        dimensions or the input format makes a new one.

        Args:
            command: The model the instance embeds with now.

        Returns:
            The space, and whether this call created it.

        Raises:
            VectorStoreUnavailableError: The instance has no vector store.
        """
        if self.vectors is None:
            raise VectorStoreUnavailableError
        spec = EmbeddingSpec(
            profile_kind=command.profile_kind,
            model=command.model,
            dimensions=command.dimensions,
            input_format=command.input_format,
        )
        for space in reversed(await self.vectors.spaces()):
            if space.spec == spec and space.state is not SpaceState.RETIRED:
                return EmbeddingSpaceOut.from_model(space, created=False)
        space = await self.vectors.create_space(spec, self.clock.now())
        return EmbeddingSpaceOut.from_model(space, created=True)
