"""``NoLogos``: the logos of a catalog that keeps none."""

from exactdocs.catalog.models import LibraryId, LibraryLogo


class NoLogos:
    """The default ``logos`` of ``build``: no library keeps a logo."""

    async def get(self, library_id: LibraryId) -> LibraryLogo | None:
        """Have none.

        Args:
            library_id: The library.

        Returns:
            Nothing.
        """
        del library_id
        return None

    async def put(self, library_id: LibraryId, logo: LibraryLogo) -> None:
        """Keep nothing.

        Args:
            library_id: The library.
            logo: The logo offered.
        """
        del library_id, logo

    async def remove(self, library_id: LibraryId) -> None:
        """Forget nothing: nothing was kept.

        Args:
            library_id: The library.
        """
        del library_id
