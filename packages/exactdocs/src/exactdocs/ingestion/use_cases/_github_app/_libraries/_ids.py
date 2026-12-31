"""Say which repository a library is read from, by GitHub's ID."""

from dataclasses import dataclass
from urllib.parse import urlsplit

from exactdocs.ingestion.models import RepositoryUrl
from exactdocs.ingestion.ports.driven import CredentialVault


@dataclass(frozen=True, slots=True, kw_only=True)
class RepositoryIds:
    """GitHub's IDs of the repositories apps read: syncs go by them, whatever the address is."""

    vault: CredentialVault
    """Knows which libraries are read with apps."""

    async def of(self, library: str, repository: RepositoryUrl) -> int | None:
        """Look the ID up.

        Args:
            library: The library ID, in any case.
            repository: Where the library comes from.

        Returns:
            The ID; None for a library that no app reads, or one of another GitHub.
        """
        wanted = library.casefold()
        for read in await self.vault.read_by_apps():
            if read.library.casefold() == wanted:
                same = urlsplit(read.scope).hostname == repository.hostname
                return read.access.repository_id if same else None
        return None
