"""Ingestion asks whether a library serves repo guidance, through retrieval."""

from dataclasses import dataclass

from pydantic import ValidationError as PydanticValidationError

from exactdocs.ingestion.models import InstructionPolicy
from exactdocs.retrieval.dtos import GetLibraryRetrievalQuery
from exactdocs.retrieval.dtos import RepoGuidance as RetrievalRepoGuidance
from exactdocs.retrieval.ports.driving import GetLibraryRetrieval
from exactdocs_kernel import NotFoundError, ValidationError


@dataclass(frozen=True, slots=True, kw_only=True)
class RetrievalGuidancePolicy:
    """Implements ``ingestion.ports.driven.GuidancePolicy`` with retrieval's library settings."""

    get_library_retrieval: GetLibraryRetrieval
    """Retrieval's settings of a library, its repo guidance among them."""

    async def instruction_policy(self, library: str) -> InstructionPolicy:
        """Keep the files when the library's repo guidance is on.

        Args:
            library: ``/owner/repo``, any letter case.

        Returns:
            ``KEEP`` for ``notes`` and ``trusted``; ``DROP`` for ``off`` and an unknown library.
        """
        try:
            found = await self.get_library_retrieval(GetLibraryRetrievalQuery(library=library))
        except NotFoundError, ValidationError, PydanticValidationError:
            return InstructionPolicy.DROP
        if found.repo_guidance is RetrievalRepoGuidance.OFF:
            return InstructionPolicy.DROP
        return InstructionPolicy.KEEP
