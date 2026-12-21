"""No library list: a sources file knows no library."""

from exactdocs.ingestion.models import KnownLibrary


class NoKnownLibraries:
    """The default ``known_libraries`` of ``build``: no library is known."""

    async def all(self) -> list[KnownLibrary]:
        """List no library.

        Returns:
            Nothing.
        """
        return []
