"""The retrieval modes the instance can run now (#730)."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import ModesOut
from exactdocs.retrieval.use_cases._modes._retrieval import RetrievalModes


@dataclass(frozen=True, slots=True, kw_only=True)
class ListModesUseCase:
    """Implements ``ports.driving.ListModes``."""

    modes: RetrievalModes
    """The instance's pipelines, roles and vector store."""

    async def __call__(self) -> ModesOut:
        """Read the instance's own roles and say which modes they run; no library is read.

        Returns:
            The modes available with the instance's roles that the account of the current
            request may use (its mode rules, #731).
        """
        return ModesOut(modes=list((await self.modes.for_caller(None)).usable()))
