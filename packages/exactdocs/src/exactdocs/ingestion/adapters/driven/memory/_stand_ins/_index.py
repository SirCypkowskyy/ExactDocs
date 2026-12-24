"""``NoIndex``: a chunk index that keeps nothing."""

from collections.abc import Mapping, Sequence

from exactdocs.ingestion.models import ArticleChunk, ImportedVersion


class NoIndex:
    """Implements ``ports.driven.ChunkIndex``; any call is a test bug. For tests."""

    async def known(
        self, config_hash: str, blob_shas: Sequence[str]
    ) -> Mapping[str, tuple[ArticleChunk, ...]]:
        """Not expected to be called.

        Args:
            config_hash: The chunker's config hash.
            blob_shas: Blob SHAs.

        Returns:
            Nothing: it always raises.
        """
        raise NotImplementedError

    async def index(self, manifest_id: str, version: ImportedVersion) -> None:
        """Not expected to be called.

        Args:
            manifest_id: The pending manifest.
            version: The imported version.
        """
        raise NotImplementedError

    async def discard(self, *, manifest_id: str | None, library: str) -> None:
        """Not expected to be called.

        Args:
            manifest_id: The pending manifest, or ``None``.
            library: The library ID.
        """
        raise NotImplementedError

    async def remove(self, manifest_ids: Sequence[str]) -> None:
        """Not expected to be called.

        Args:
            manifest_ids: The deleted manifests.
        """
        raise NotImplementedError

    async def retag(self, manifest_id: str, tags: Mapping[str, tuple[str, ...]]) -> None:
        """Not expected to be called.

        Args:
            manifest_id: The manifest.
            tags: Tags by article path.
        """
        raise NotImplementedError
