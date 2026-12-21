"""No library texts: no title or description can be stored."""

from exactdocs_kernel import NotFoundError


class NoTexts:
    """The default ``texts`` of ``build``: no library is known, so none can be edited."""

    async def save(self, library: str, *, title: str | None, description: str | None) -> None:
        """Refuse: no library is known.

        Args:
            library: The library ID.
            title: The new title.
            description: The new description.

        Raises:
            NotFoundError: Always.
        """
        del title, description
        message = f"library {library!r} not found"
        raise NotFoundError(message)
