"""How an import reads one batch of files: their text, or the article another markup converts to."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from exactdocs.ingestion.constants._use_cases import _CASE_CLASH
from exactdocs.ingestion.errors import ImportTooLargeError
from exactdocs.ingestion.models import (
    ExpandedSource,
    NotThisMarkup,
    ParsedArticle,
    PathSelection,
    ProblemCode,
    converted_article,
    converted_key,
    needs_conversion,
)
from exactdocs.ingestion.ports.driven import GitGateway, IncludedFiles, JobProgress, MarkupConverter
from exactdocs.ingestion.use_cases._imports._markup import MarkupReaders
from exactdocs.ingestion.use_cases._imports._parsing._articles import one_file, shown_path
from exactdocs.ingestion.use_cases._imports._parsing._batch_input import BatchInput
from exactdocs.ingestion.use_cases._imports._parsing._unparsable import Unparsable
from exactdocs.ingestion.use_cases._imports._reading._converters import VersionConverters
from exactdocs.ingestion.use_cases._imports._reading._files import load_file
from exactdocs.ingestion.use_cases._imports._reading._included import CheckoutFiles
from exactdocs.ingestion.use_cases._imports._skips import Skip
from exactdocs.ingestion.use_cases._imports._version._reasons import markup_name


@dataclass(frozen=True, slots=True, kw_only=True)
class BatchReader:
    """Reads a batch's files within the article and import budgets, converting other markups."""

    gateway: GitGateway
    """Says which files the checkout left out."""
    markup: MarkupReaders
    """Converts the articles in other markups."""
    max_article_bytes: int
    """The most bytes one article may have; a bigger one is skipped."""
    max_import_bytes: int
    """The most bytes of text the version's articles may add up to."""

    def converters(self, paths: Sequence[str]) -> VersionConverters:
        """Prepare the converters of a version; its files are read once a batch needs one.

        Args:
            paths: The version's selected files.

        Returns:
            The converters, for every batch.
        """
        return VersionConverters(
            gateway=self.gateway,
            markup=self.markup,
            paths=paths,
            max_article_bytes=self.max_article_bytes,
            max_import_bytes=self.max_import_bytes,
        )

    async def read(
        self, folder: Path, given: BatchInput, progress: JobProgress
    ) -> tuple[list[tuple[str, str, str] | Skip], int]:
        """Read the batch's files: ``(path, blob SHA, text)`` or why skipped; the bytes used.

        Args:
            folder: The checkout's folder.
            given: The batch's files and the bytes the steps before it used.
            progress: Where the job reports.

        Returns:
            Each file's text or skip, and the bytes of text used so far.

        Raises:
            ImportTooLargeError: The text adds up to more than ``max_import_bytes``.
        """
        read: list[tuple[str, str, str] | Skip] = []
        used = given.used
        left = set(self.gateway.left_out(folder))
        for offset, path in enumerate(given.paths, 1):
            if path in left:
                result = Skip(code=ProblemCode.UNREADABLE, reason=_CASE_CLASH)
            else:
                result = await asyncio.to_thread(load_file, folder, path, self.max_article_bytes)
            if isinstance(result, Skip):
                read.append(result)
            else:
                blob_sha, text, size = result
                used += size
                if used > self.max_import_bytes:
                    raise ImportTooLargeError(self.max_import_bytes)
                read.append((path, blob_sha, text))
            if offset < len(given.paths):  # the caller reports the last one, also on a replay
                await progress.report(done=given.first + offset, total=given.total)
        return read, used

    async def converted(
        self,
        folder: Path,
        converters: VersionConverters,
        read: list[tuple[str, str, str] | Skip],
        used: int,
        selection: PathSelection,
    ) -> tuple[list[tuple[str, str, str | ExpandedSource | ParsedArticle] | Skip], int]:
        """Convert the files read in other markups into articles, keyed by what they depend on.

        The includes of a Markdown file are expanded; it is keyed so once a file was read for it.

        The files their includes read count toward ``max_import_bytes`` too. A file no converter
        takes is skipped.

        Args:
            folder: The checkout's folder.
            converters: The version's converters.
            read: Each file's ``(path, blob SHA, text)`` or skip.
            used: The bytes of text used so far.
            selection: The library's paths, which a Markdown file's includes must be inside.

        Returns:
            The same list, a converted file as ``(path, key, article)``, and the bytes used.

        Raises:
            ImportTooLargeError: The text adds up to more than ``max_import_bytes``.
        """
        result: list[tuple[str, str, str | ExpandedSource | ParsedArticle] | Skip] = []
        for item in read:
            if isinstance(item, Skip):
                result.append(item)
                continue
            if not needs_conversion(item[0]):
                markdown, size = await self._with_includes(folder, item, selection)
                used += size
                if used > self.max_import_bytes:
                    raise ImportTooLargeError(self.max_import_bytes)
                result.append(markdown)
                continue
            path, _, text = item
            lowered = path.lower()
            converter = next(
                (c for c in await converters.get(folder) if lowered.endswith(c.suffixes)), None
            )
            if converter is None:
                reason = f"{markup_name(path)} is not converted here"
                result.append(Skip(code=ProblemCode.UNREADABLE, reason=reason))
                continue
            files = CheckoutFiles(folder=folder, limit=self.max_article_bytes)
            converted = await asyncio.to_thread(self._article, converter, path, text, files)
            used += files.used
            if used > self.max_import_bytes:
                raise ImportTooLargeError(self.max_import_bytes)
            if isinstance(converted, NotThisMarkup | Unparsable):
                result.append(Skip(code=ProblemCode.UNPARSABLE, reason=converted.reason))
                continue
            article, others = converted
            key = converted_key(path, text, files.read_files, converter.version, others)
            result.append((path, key, article))
        return result, used

    async def _with_includes(
        self, folder: Path, item: tuple[str, str, str], selection: PathSelection
    ) -> tuple[tuple[str, str, str | ExpandedSource] | Skip, int]:
        """Expand the includes of one Markdown file.

        Args:
            folder: The checkout's folder.
            item: Its ``(path, blob SHA, text)``.
            selection: The library's paths.

        Returns:
            The file, its text expanded and keyed by the files read when it has includes, or why
            it is left out; and the bytes those files had.
        """
        if self.markup.includes is None:
            return item, 0
        path, blob_sha, text = item
        files = CheckoutFiles(folder=folder, limit=self.max_article_bytes, within=selection)
        expanded = await asyncio.to_thread(
            one_file, shown_path(path), partial(self.markup.includes.expand, path, text, files)
        )
        if isinstance(expanded, Unparsable):
            return Skip(code=ProblemCode.UNPARSABLE, reason=expanded.reason), files.used
        if expanded is None:
            return item, 0
        key = blob_sha
        if files.read_files:  # another text than the blob's: it changes with those files
            key = converted_key(path, text, files.read_files, self.markup.includes.version)
        return (path, key, expanded), files.used

    @staticmethod
    def _article(
        converter: MarkupConverter, path: str, text: str, files: IncludedFiles
    ) -> tuple[ParsedArticle, Sequence[str]] | NotThisMarkup | Unparsable:
        """Convert one file and read the Markdown it gives, each within its own time limit.

        Args:
            converter: The converter of its markup.
            path: The file's repository path.
            text: Its text.
            files: Reads the files its includes name.

        Returns:
            The article and what else it was made from (``ConvertedArticle.used``), or why the file
            is not in that markup or could not be read.
        """
        shown = shown_path(path)
        converted = one_file(shown, partial(converter.convert, path, text, files))
        if isinstance(converted, NotThisMarkup | Unparsable):
            return converted
        article = one_file(shown, partial(converted_article, path, converted))
        return article if isinstance(article, Unparsable) else (article, converted.used)
