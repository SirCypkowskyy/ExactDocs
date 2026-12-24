"""``NoStoredTags``: a store without imported tags."""

from collections.abc import Mapping

from exactdocs.ingestion.models import ImportedTags, StoredTags


class NoStoredTags:
    """Implements ``ports.driven.ImportedTagStore``; any call is a test bug. For tests."""

    async def stored_tags(self, library: str, ref: str) -> StoredTags | None:
        """Not expected to be called.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            Nothing: it always raises.
        """
        raise NotImplementedError

    async def set_imported_tags(
        self, manifest_id: str, tags: Mapping[str, ImportedTags]
    ) -> Mapping[str, tuple[str, ...]]:
        """Not expected to be called.

        Args:
            manifest_id: The manifest.
            tags: Imported tags with their sources, by article path.

        Returns:
            Nothing: it always raises.
        """
        raise NotImplementedError
