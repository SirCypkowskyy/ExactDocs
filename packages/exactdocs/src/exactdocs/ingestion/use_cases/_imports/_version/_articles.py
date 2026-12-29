"""How an import parses and chunks its files, ``batch_files`` of them per durable step."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from functools import partial

from exactdocs.ingestion.constants import KNOWN_BATCH, MAX_WANTED_IMAGES, PARSER_VERSION
from exactdocs.ingestion.models import (
    ArticleChunk,
    ImportedArticle,
    ImportSource,
    ParsedArticle,
    ProblemCode,
    imported_tags,
    needs_conversion,
)
from exactdocs.ingestion.ports.driven import (
    Checkpoints,
    Chunker,
    ChunkIndex,
    JobProgress,
    StoredArticleSource,
)
from exactdocs.ingestion.use_cases._imports._articles import BatchArticle
from exactdocs.ingestion.use_cases._imports._batches import Batch
from exactdocs.ingestion.use_cases._imports._parsing._articles import (
    cut_articles,
    parse_batch,
    shown_path,
)
from exactdocs.ingestion.use_cases._imports._parsing._batch_input import BatchInput
from exactdocs.ingestion.use_cases._imports._reading._checkout import Checkout
from exactdocs.ingestion.use_cases._imports._skips import Skip
from exactdocs.ingestion.use_cases._imports._version._reading import BatchReader


@dataclass(frozen=True, slots=True, kw_only=True)
class ArticleBatches:
    """Parses and chunks the selected files batch by batch, taking what earlier imports stored."""

    checkpoints: Checkpoints
    """Makes each batch a durable step."""
    batch_files: int
    """Files parsed and chunked per durable step."""
    index: ChunkIndex
    """Tells which blobs are chunked already."""
    stored: StoredArticleSource | None
    """What earlier imports stored; without it every file is parsed."""
    reader: BatchReader
    """Reads each batch's files."""

    async def read(
        self,
        checkout: Checkout,
        library: str,
        ref: str,
        paths: Sequence[str],
        source: ImportSource,
        chunker: Chunker,
        progress: JobProgress,
    ) -> tuple[list[ImportedArticle], list[str]]:
        """Return the articles and the image paths they reference (first-seen order).

        One durable step per ``batch_files`` files. What a step returns is all that later steps
        and the progress depend on, so a replayed step leaves the job as the first run did.

        Args:
            checkout: The commit's checkout.
            library: The library ID.
            ref: The version's ref.
            paths: The selected files.
            source: The library's settings.
            chunker: Cuts with the chunking the import read first.
            progress: Where the job reports.

        Returns:
            The articles, and the image paths they reference (at most ``MAX_WANTED_IMAGES``).
        """
        total, config_hash = len(paths), chunker.config_hash
        await progress.report(done=0, total=total)
        articles: list[BatchArticle] = []
        chunks: dict[str, tuple[ArticleChunk, ...]] = {}
        stored: set[str] = set()
        used = taken = 0
        converters = self.reader.converters(paths)
        for start in range(0, total, self.batch_files):
            files = paths[start : start + self.batch_files]
            batch = await self.checkpoints.step(
                f"parse and chunk files {start + 1}-{start + len(files)}",
                partial(
                    self._batch,
                    checkout,
                    BatchInput(
                        paths=files,
                        first=start,
                        total=total,
                        used=used,
                        known=dict(chunks),
                        source=source,
                        config_hash=config_hash,
                        chunker=chunker,
                        converters=converters,
                        library=library,
                        ref=ref,
                    ),
                    progress,
                ),
            )
            used = batch.used
            for path, code, reason in batch.problems:
                await progress.problem(path, code, reason)
            articles.extend(batch.articles)
            chunks |= {a.imported.blob_sha: a.imported.chunks for a in batch.articles}
            stored |= batch.stored
            taken += batch.taken
            await progress.report(done=start + len(files), total=total)
            await progress.chunking(
                chunked=len(chunks.keys() - stored),
                reused=sum(article.imported.blob_sha in stored for article in articles),
            )
            await progress.parsing(parsed=len(articles) - taken, taken=taken)
        wanted = list(dict.fromkeys(image for article in articles for image in article.images))
        if len(wanted) > MAX_WANTED_IMAGES:
            reason = f"{len(wanted) - MAX_WANTED_IMAGES} more images are referenced; not looked at"
            await progress.problem("", ProblemCode.TRUNCATED, reason)
        return [article.imported for article in articles], wanted[:MAX_WANTED_IMAGES]

    async def _batch(self, checkout: Checkout, given: BatchInput, progress: JobProgress) -> Batch:
        """Read some files; parse the ones not stored before, chunk the blobs not chunked before.

        A file an earlier import stored at the same path with the same parser is not parsed: its
        title, front matter and text are taken as stored, its tags derived again.

        Args:
            checkout: The commit's checkout.
            given: The batch's files and what the steps before it fixed.
            progress: Where the job reports.

        Returns:
            The batch's articles, problems and counts.
        """
        folder = await checkout.folder()
        read, used = await self.reader.converted(
            folder,
            given.converters,
            *await self.reader.read(folder, given, progress),
            given.source.selection,
        )
        files = [
            (path, sha)
            for path, sha, _ in (r for r in read if not isinstance(r, Skip))
            if not needs_conversion(path)  # its key is not its blob: it is converted again
        ]
        found = await self._stored(given.library, given.ref, files)
        loaded, problems = parse_batch(given.paths, read, found)
        known = given.known
        asked = [sha for sha in dict.fromkeys(sha for _, sha, _ in loaded) if sha not in known]
        chunked: dict[str, tuple[ArticleChunk, ...]] = {}
        for start in range(0, len(asked), KNOWN_BATCH):
            chunked |= await self.index.known(given.config_hash, asked[start : start + KNOWN_BATCH])
        unknown: dict[str, ParsedArticle] = {}
        for _, blob_sha, parsed in loaded:
            if blob_sha not in known and blob_sha not in chunked:
                unknown.setdefault(blob_sha, parsed)
        cut, failed = await asyncio.to_thread(cut_articles, given.chunker, unknown)
        problems.extend(  # every path of a blob the chunker failed on is left out
            (shown_path(path), ProblemCode.UNPARSABLE, failed[sha])
            for path, sha, _ in loaded
            if sha in failed
        )
        loaded = [file for file in loaded if file[1] not in failed]
        every = {**known, **chunked, **cut}
        tags = {
            path: imported_tags(path, parsed.tags, given.source.tag_rules)
            for path, _, parsed in loaded
        }
        return Batch(
            articles=tuple(
                BatchArticle(
                    imported=ImportedArticle(
                        path=path,
                        blob_sha=blob_sha,
                        title=parsed.title,
                        tags=tags[path].tags,
                        imported=tags[path],
                        front_matter=parsed.front_matter,
                        content=parsed.body,
                        chunks=every[blob_sha],
                    ),
                    images=parsed.images,
                )
                for path, blob_sha, parsed in loaded
            ),
            problems=tuple(problems),
            stored=frozenset(chunked),
            used=used,
            taken=sum((path, sha) in found for path, sha, _ in loaded),
        )

    async def _stored(
        self, library: str, ref: str, files: Sequence[tuple[str, str]]
    ) -> dict[tuple[str, str], ParsedArticle]:
        """Rebuild the articles earlier imports stored for these files, by ``(path, blob SHA)``.

        A file the store cannot answer for, or whose rebuild needs a parse, is left out.

        Args:
            library: The library ID.
            ref: The version being imported.
            files: ``(path, blob SHA)`` of each file read.

        Returns:
            The parsed articles, by ``(path, blob SHA)``.
        """
        if self.stored is None:
            return {}
        found: dict[tuple[str, str], ParsedArticle] = {}
        for start in range(0, len(files), KNOWN_BATCH):
            batch = files[start : start + KNOWN_BATCH]
            for article in await self.stored.find(library, ref, PARSER_VERSION, batch):
                if (parsed := article.parsed()) is not None:
                    found[article.path, article.blob_sha] = parsed
        return found
