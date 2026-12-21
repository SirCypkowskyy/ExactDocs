"""No settings store: no library can be edited."""

from collections.abc import Sequence

from exactdocs.ingestion.models import ChunkingConfig, PathSelection, TagRule
from exactdocs_kernel import NotFoundError


class NoSettings:
    """The default ``settings`` of ``build``: no library is known, so none can be edited."""

    async def save(
        self,
        library: str,
        selection: PathSelection,
        tag_rules: Sequence[TagRule],
        chunking: ChunkingConfig,
    ) -> None:
        """Refuse: no library is known.

        Args:
            library: The library ID.
            selection: The paths to import.
            tag_rules: Tags given to articles by path.
            chunking: How articles are cut into chunks.

        Raises:
            NotFoundError: Always.
        """
        del selection, tag_rules, chunking
        message = f"library {library!r} not found"
        raise NotFoundError(message)
