"""Copy articles' current tags onto their chunk rows."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import RetagArticlesCommand, RetaggedChunks
from exactdocs.retrieval.ports.driven import ChunkRepository
from exactdocs.retrieval.use_cases._external import ExternalIndexes


@dataclass(frozen=True, slots=True, kw_only=True)
class RetagArticlesUseCase:
    """Implements ``ports.driving.RetagArticles``."""

    chunks: ChunkRepository
    """Holds the chunk rows' tag copies."""
    external: ExternalIndexes | None = None
    """The external backends, whose entries carry the tags too."""

    async def __call__(self, command: RetagArticlesCommand) -> RetaggedChunks:
        """Overwrite the tag copies of the named articles' chunk rows (and their external entries).

        The external entries are written whether or not a row changed: a re-tag retried after a
        backend failed finds the rows already changed, and must still write the entries.

        Args:
            command: The manifest and each article's current tags.

        Returns:
            How many chunk rows got other tags.
        """
        tags = {a.path: tuple(dict.fromkeys(a.tags)) for a in command.articles}
        changed = await self.chunks.set_tags(command.manifest_id, tags)
        if self.external is not None and tags:
            await self.external.refresh(command.manifest_id, frozenset(tags))
        return RetaggedChunks(chunks=changed)
