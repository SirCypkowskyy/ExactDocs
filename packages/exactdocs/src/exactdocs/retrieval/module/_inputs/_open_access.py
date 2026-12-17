"""The access policy of a process without roles."""

from collections.abc import Collection

from exactdocs.retrieval.models import Access


class OpenAccess:
    """The default ``access`` of a build: no roles, as in a local process the owner runs."""

    async def allows(self, library: str, access: Access) -> bool:
        """Allow everything.

        Args:
            library: The library.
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
