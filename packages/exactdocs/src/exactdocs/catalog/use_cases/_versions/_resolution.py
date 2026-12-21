"""Resolve ``/owner/repo[/ref]`` to exactly one version."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ResolvedVersion, ResolveVersionQuery
from exactdocs.catalog.models import Access, ParsedId
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository
from exactdocs.catalog.use_cases._lookups import read_version, require


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolveVersionUseCase:
    """Implements ``ports.driving.ResolveVersion``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ResolveVersionQuery) -> ResolvedVersion:
        """Resolve `/owner/repo[/ref]` to exactly one version.

        Args:
            query: `/owner/repo` or `/owner/repo/<ref>`.

        Returns:
            The version it names, with its library.
        """
        await require(self.access, ParsedId.parse(query.id).library.value, Access.READ)
        target = ParsedId.parse(query.id)
        library, version, notes = await read_version(self.repository, target.library, target.ref)
        return ResolvedVersion.from_library(library, version, notes=notes)
