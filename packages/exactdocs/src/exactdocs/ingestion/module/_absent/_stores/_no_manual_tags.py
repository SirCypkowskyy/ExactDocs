"""No manual tag store: no library can be tagged."""

from collections.abc import Sequence
from typing import Never

from exactdocs_kernel import NotFoundError


class NoManualTags:
    """The default ``manual_tags`` of ``build``: no library is known, so none can be tagged."""

    async def set_tags(self, library: str, path: str, tags: Sequence[str]) -> Never:
        """Refuse: no library is known.

        Args:
            library: The library ID.
            path: The article's path.
            tags: The manual tags.

        Raises:
            NotFoundError: Always.
        """
        del path, tags
        message = f"library {library!r} not found"
        raise NotFoundError(message)
