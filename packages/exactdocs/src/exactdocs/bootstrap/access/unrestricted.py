"""Library roles for a process the owner runs: nobody is refused (``serve --stdio``)."""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True, slots=True, kw_only=True)
class UnrestrictedAccess:
    """Implements the ``AccessPolicy`` ports of catalog, ingestion and retrieval with no roles."""

    async def can_create(self, library: str | None = None) -> bool:
        """Allow creation by the local process.

        Args:
            library: Proposed ID, if known.

        Returns:
            Always True.
        """
        del library
        return True

    async def allows(self, library: str, access: StrEnum) -> bool:
        """Allow everything.

        Args:
            library: The library ID.
            access: The role the action needs.

        Returns:
            Always ``True``.
        """
        del library, access
        return True

    async def readable(self, libraries: Collection[str]) -> frozenset[str]:
        """Allow reading every library.

        Args:
            libraries: Library IDs.

        Returns:
            All of them, lower-case.
        """
        return frozenset(library.casefold() for library in libraries)

    async def set_private(self, library: str, *, private: bool) -> None:
        """Note nothing: without roles, no rule reaches a library.

        Args:
            library: The library ID.
            private: Whether it is private.
        """
        del library, private

    async def claim(self, library: str) -> None:
        """Record nobody as the creator.

        Args:
            library: The library ID.
        """
        del library

    async def forget(self, library: str) -> None:
        """Forget nothing: nothing was recorded.

        Args:
            library: The library ID.
        """
        del library
