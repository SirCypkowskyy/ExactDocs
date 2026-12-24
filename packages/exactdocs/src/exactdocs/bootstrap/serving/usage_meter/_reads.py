"""The ports that serve one article or chunk, counted as reads."""

from dataclasses import dataclass

from exactdocs.bootstrap.serving.usage_meter._meter import Meter
from exactdocs.catalog.dtos import Article, GetArticleQuery
from exactdocs.catalog.ports.driving import GetArticle
from exactdocs.retrieval.dtos import ChunkOut, ReadChunkQuery
from exactdocs.retrieval.ports.driving import ReadChunk
from exactdocs.usage.models import Operation


@dataclass(frozen=True, slots=True, kw_only=True)
class MeteredGetArticle:
    """Catalog's ``GetArticle``, each article served counted as a read."""

    get_article: GetArticle
    """The catalog's use case."""
    meter: Meter
    """Counts the read."""

    async def __call__(self, query: GetArticleQuery) -> Article:
        """Read the article, then count it.

        Args:
            query: The version and the article path.

        Returns:
            The article.
        """
        article = await self.get_article(query)
        await self.meter.count(Operation.READ, [article.library])
        return article


@dataclass(frozen=True, slots=True, kw_only=True)
class MeteredReadChunk:
    """Retrieval's ``ReadChunk``, each chunk served counted as a read."""

    read_chunk: ReadChunk
    """Retrieval's use case."""
    meter: Meter
    """Counts the read."""

    async def __call__(self, query: ReadChunkQuery) -> ChunkOut:
        """Read the chunk, then count it.

        Args:
            query: The chunk ID.

        Returns:
            The chunk.
        """
        chunk = await self.read_chunk(query)
        await self.meter.count(Operation.READ, [chunk.library])
        return chunk
