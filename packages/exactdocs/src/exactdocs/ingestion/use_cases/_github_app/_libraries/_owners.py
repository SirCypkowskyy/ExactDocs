"""Say which account owns the repository of a library."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from exactdocs.ingestion.models import RepositoryUrl
from exactdocs.ingestion.ports.driven import KnownLibraries


@dataclass(frozen=True, slots=True, kw_only=True)
class RepositoryOwners:
    """The accounts libraries come from: an ID may be any, only the address names the account."""

    known: KnownLibraries
    """Knows where every library comes from."""

    async def of(self, libraries: Collection[str]) -> Mapping[str, str]:
        """Look the accounts up.

        Args:
            libraries: The library IDs, in any case.

        Returns:
            The account by case-folded library ID, without those the instance does not list.
        """
        if not libraries:
            return {}
        wanted = {library.casefold() for library in libraries}
        return {
            library.library_id.casefold(): RepositoryUrl.parse(library.source_url).owner_and_name[0]
            for library in await self.known.all()
            if library.library_id.casefold() in wanted
        }
