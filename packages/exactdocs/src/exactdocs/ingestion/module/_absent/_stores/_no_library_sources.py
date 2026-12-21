"""No library sources: no library is known."""

from typing import Never

from exactdocs.ingestion.models import GitRename, ImportedRef
from exactdocs_kernel import NotFoundError


class NoLibrarySources:
    """The default ``sources`` of ``build``: no library is known, so no version can be added."""

    async def get(self, library: str) -> Never:
        """Refuse: no library is known.

        Args:
            library: The library ID.

        Raises:
            NotFoundError: Always.
        """
        message = f"library {library!r} not found"
        raise NotFoundError(message)

    async def imported_versions(self, library: str) -> list[ImportedRef]:
        """Refuse: no library is known.

        Args:
            library: The library ID.

        Returns:
            Never: ``get`` raises ``NotFoundError``.
        """
        await self.get(library)
        return []

    async def renames_of(self, library: str, ref: str) -> list[GitRename]:
        """Know no renames.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            No renames.
        """
        del library, ref
        return []
