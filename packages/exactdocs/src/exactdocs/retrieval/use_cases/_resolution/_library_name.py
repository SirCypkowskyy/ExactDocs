"""The one readable library a name means."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import ResolvedLibraryOut, ResolveLibraryNameQuery
from exactdocs.retrieval.models import Candidate
from exactdocs.retrieval.ports.driven import AccessPolicy, Libraries
from exactdocs.retrieval.use_cases._name_match import name_match, named_library


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolveLibraryNameUseCase:
    """Implements ``ports.driving.ResolveLibraryName``."""

    libraries: Libraries
    """The catalog's libraries, matched by name."""
    access: AccessPolicy
    """Decides what the caller may read: other libraries are never named or picked."""

    async def __call__(self, query: ResolveLibraryNameQuery) -> ResolvedLibraryOut:
        """Pick the one readable library the name means, as ``resolve-library-id`` matches names.

        Args:
            query: The name.

        Returns:
            The library's ID.
        """
        named = [
            Candidate(library=lib, match=found)
            for lib in await self.libraries.all()
            if (found := name_match(query.name, lib)) is not None
        ]
        allowed = await self.access.readable([c.library.id for c in named])
        readable = [c for c in named if c.library.id.casefold() in allowed]
        return ResolvedLibraryOut(name=query.name, id=named_library(query.name, readable).id)
