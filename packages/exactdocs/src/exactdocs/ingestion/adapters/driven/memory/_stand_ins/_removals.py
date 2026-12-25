"""``NoRemovals``: refuses to remove anything."""

from exactdocs.ingestion.models import Removed


class NoRemovals:
    """Implements ``ports.driven.Removals``; any call is a test bug. For tests."""

    async def remove_version(self, library: str, ref: str) -> Removed:
        """Not expected to be called.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            Nothing: it always raises.
        """
        raise NotImplementedError

    async def remove_library(self, library: str) -> Removed:
        """Not expected to be called.

        Args:
            library: The library ID.

        Returns:
            Nothing: it always raises.
        """
        raise NotImplementedError
