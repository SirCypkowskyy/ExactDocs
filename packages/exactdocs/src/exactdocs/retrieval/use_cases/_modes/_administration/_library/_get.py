"""Read a library's retrieval mode and the one its searches use now."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import GetLibraryRetrievalQuery, LibraryRetrievalOut
from exactdocs.retrieval.errors import UnknownLibraryError
from exactdocs.retrieval.models import Access
from exactdocs.retrieval.ports.driven import AccessPolicy, Libraries
from exactdocs.retrieval.use_cases._access import require
from exactdocs.retrieval.use_cases._modes._administration._library._retrieval import (
    library_retrieval,
)
from exactdocs.retrieval.use_cases._modes._retrieval import RetrievalModes


@dataclass(frozen=True, slots=True, kw_only=True)
class GetLibraryRetrievalUseCase:
    """Implements ``ports.driving.GetLibraryRetrieval``."""

    libraries: Libraries
    """Spells the library ID as the catalog does."""
    modes: RetrievalModes
    """The instance's modes and the libraries' settings."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetLibraryRetrievalQuery) -> LibraryRetrievalOut:
        """Read the library's mode and the one its searches use now.

        Args:
            query: The library.

        Returns:
            Its setting, the effective mode and the modes available.

        Raises:
            UnknownLibraryError: There is no such library.
        """
        await require(self.access, query.library, Access.READ)
        library = await self.libraries.canonical_id(query.library)
        if library is None:
            raise UnknownLibraryError(query.library)
        mode = await self.modes.library_modes.mode_of(library)
        ai = await self.modes.library_modes.ai_of(library)
        return await library_retrieval(self.modes, library, mode, ai)
