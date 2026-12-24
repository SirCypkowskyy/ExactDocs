"""``NoCopier``: never copies a version."""

from exactdocs.ingestion.models import CopiedVersion


class NoCopier:
    """Implements ``ports.driven.VersionCopier``; any call is a test bug. For tests."""

    async def copy(self, library: str, ref: str, *, content_version: int) -> CopiedVersion | None:
        """Not expected to be called.

        Args:
            library: The library ID.
            ref: The version's ref.
            content_version: The parser version.

        Returns:
            Nothing: it always raises.
        """
        raise NotImplementedError
