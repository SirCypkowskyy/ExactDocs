"""Whether the vector store can search, once an embedding model is configured."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import VectorStoreStateOut
from exactdocs.retrieval.models import ModelRole
from exactdocs.retrieval.use_cases._modes._retrieval import RetrievalModes


@dataclass(frozen=True, slots=True, kw_only=True)
class GetVectorStoreStateUseCase:
    """Implements ``ports.driving.GetVectorStoreState``."""

    modes: RetrievalModes
    """The roles configured and the vector store the hybrid modes search."""

    async def __call__(self) -> VectorStoreStateOut:
        """Check the store only when the instance embeds (the embedding model is instance-wide).

        Returns:
            What the store needs, and whether it can search (``None``: not checked).
        """
        vectors = self.modes.vectors
        if vectors is None:
            return VectorStoreStateOut(requirement=None, available=None)
        # A library without overrides: the instance's roles (no library overrides the embedder).
        roles = await self.modes.roles.configured(None)
        if ModelRole.EMBEDDING not in roles:
            return VectorStoreStateOut(requirement=vectors.requirement(), available=None)
        return VectorStoreStateOut(
            requirement=vectors.requirement(), available=await vectors.available()
        )
