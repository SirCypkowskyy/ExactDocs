"""The converters of one version's articles, some of which know all of its files."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from exactdocs.ingestion.ports.driven import GitGateway, MarkupConverter
from exactdocs.ingestion.use_cases._imports._markup import MarkupReaders
from exactdocs.ingestion.use_cases._imports._reading._included import CheckoutFiles
from exactdocs.ingestion.use_cases._imports._reading._sources import CheckoutSources


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- built when needed
class VersionConverters:
    """The converters of one import's version, indexed when a batch first converts an article.

    The index is no durable step: it is the same for the same commit and paths, so an import that
    resumes builds it again, and only when it still has articles to convert.
    """

    gateway: GitGateway
    """Says which files the checkout left out."""
    markup: MarkupReaders
    """The converters, and the indexers that give more of them."""
    paths: Sequence[str]
    """The version's selected files: the only articles an index reads."""
    max_article_bytes: int
    """The most bytes one article may have, and the files its declarations name."""
    max_import_bytes: int
    """The most bytes of text the version's articles may add up to."""
    ready: tuple[MarkupConverter, ...] | None = None
    """The converters, once indexed."""

    async def get(self, folder: Path) -> tuple[MarkupConverter, ...]:
        """Index the version the first time; later calls return the same converters.

        Args:
            folder: The checkout's folder.

        Returns:
            The converters.
        """
        if self.ready is None:
            left = set(self.gateway.left_out(folder))
            indexed: list[MarkupConverter] = []
            for indexer in self.markup.indexers:
                sources = CheckoutSources(
                    folder=folder,
                    paths=sorted(
                        path
                        for path in self.paths
                        if path.lower().endswith(indexer.suffixes) and path not in left
                    ),
                    max_article_bytes=self.max_article_bytes,
                    max_import_bytes=self.max_import_bytes,
                )
                files = CheckoutFiles(folder=folder, limit=self.max_article_bytes)
                indexed.append(await asyncio.to_thread(indexer.index, sources, files))
            self.ready = (*self.markup.converters, *indexed)
        return self.ready
