"""Tag an article by hand."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import TagArticleCommand, TaggedArticle
from exactdocs.ingestion.models import Access
from exactdocs.ingestion.ports.driven import AccessPolicy, ChunkIndex, LibraryLocks, ManualTagStore
from exactdocs.ingestion.use_cases._access import require_role


@dataclass(frozen=True, slots=True, kw_only=True)
class TagArticleUseCase:
    """Implements ``ports.driving.TagArticle``.

    The catalog re-tags its manifests, then the chunk index gets the same tags. The library's
    lock (``locks``, shared with the importer) keeps that pair whole against an import that
    re-tags the manifest it is about to activate: otherwise the older of two writes could land
    last in the chunk index. On SQLite one process runs the jobs and serves the API, so
    ``TagLocks`` is enough; processes sharing a PostgreSQL database share an advisory lock.
    """

    tags: ManualTagStore
    """Where manual tags are kept."""
    index: ChunkIndex
    """Where the chunks' tags are refreshed."""
    locks: LibraryLocks
    """The library's tag lock, shared with the importer."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: TagArticleCommand) -> TaggedArticle:
        """Store the tags, then copy every touched article's tags onto its chunks.

        Args:
            command: The library, the article path and its new manual tags.

        Returns:
            The path with its manual tags now.
        """
        await require_role(self.access, command.library, Access.CONTRIBUTE)
        async with self.locks.of(command.library):
            tagged = await self.tags.set_tags(command.library, command.path, command.tags)
            for manifest_id, articles in tagged.retagged.items():
                await self.index.retag(manifest_id, articles)
        return TaggedArticle(library=tagged.library, path=tagged.path, tags=list(tagged.tags))
