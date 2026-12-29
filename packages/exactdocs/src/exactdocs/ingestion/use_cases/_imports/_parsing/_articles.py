"""Parsing and chunking a batch's files, one file's failure listed as that file's problem."""

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import partial

from exactdocs.ingestion.errors import FileTooSlowError
from exactdocs.ingestion.models import (
    ArticleChunk,
    CopiedArticle,
    ExpandedSource,
    ParsedArticle,
    ProblemCode,
    StoredArticle,
    markdown_include_problems,
    parse_article,
    time_limit,
)
from exactdocs.ingestion.ports.driven import Chunker
from exactdocs.ingestion.use_cases._imports._parsing._unparsable import Unparsable
from exactdocs.ingestion.use_cases._imports._skips import Skip

log = logging.getLogger(__name__)


def parse_batch(
    paths: Sequence[str],
    read: Sequence[tuple[str, str, str | ExpandedSource | ParsedArticle] | Skip],
    found: Mapping[tuple[str, str], ParsedArticle],
) -> tuple[list[tuple[str, str, ParsedArticle]], list[tuple[str, ProblemCode, str]]]:
    """Parse the files read, unless an earlier import stored them; list every file's problems.

    CPU-bound: call it in a thread.

    A file skipped while reading, or that cannot be parsed, is left out with a problem; an
    article imported with notes on its front matter is listed with them, and unexpanded Markdown
    includes are listed as markup problems. A converted file (reStructuredText, AsciiDoc) is taken
    as it is, its notes listed as markup problems too; it is not checked for Markdown includes,
    since ``{!path!}`` is plain text in its own markup (#862).

    Args:
        paths: The batch's files.
        read: Each file's ``(path, blob SHA or key, text or converted article)`` or why it was
            skipped, in ``paths`` order. The includes an expanded text still misses are listed.
        found: What earlier imports stored, by ``(path, blob SHA)``.

    Returns:
        ``(path, blob SHA, article)`` of each article, and ``(path, code, reason)`` of each
        problem.
    """
    loaded: list[tuple[str, str, ParsedArticle]] = []
    problems: list[tuple[str, ProblemCode, str]] = []
    for path, result in zip(paths, read, strict=True):
        shown = shown_path(path)
        if isinstance(result, Skip):
            problems.append((shown, result.code, result.reason))
            continue
        _, blob_sha, text = result
        if isinstance(text, ExpandedSource):
            problems.extend((shown, ProblemCode.MARKUP, note) for note in text.problems)
            text = text.text
        code = ProblemCode.FRONT_MATTER
        includes: tuple[str, ...] = ()
        if isinstance(text, ParsedArticle):
            parsed, code = text, ProblemCode.MARKUP
        else:
            known = found.get((path, blob_sha))
            fresh = one_file(shown, partial(_parsed, path, text, known))
            if isinstance(fresh, Unparsable):  # the version imports without it
                problems.append((shown, ProblemCode.UNPARSABLE, fresh.reason))
                continue
            parsed, includes = fresh
        loaded.append((path, blob_sha, parsed))
        # The article is imported; the note is listed.
        problems.extend((shown, code, note) for note in parsed.problems)
        problems.extend((shown, ProblemCode.MARKUP, note) for note in includes)
    return loaded, problems


def _parsed(
    path: str, text: str, known: ParsedArticle | None
) -> tuple[ParsedArticle, tuple[str, ...]]:
    """Parse one Markdown file, unless an earlier import stored it, and look for its includes.

    Args:
        path: The file's repository path.
        text: Its text.
        known: What an earlier import stored.

    Returns:
        The article, and a problem for each Markdown include it leaves unexpanded.
    """
    article = known or parse_article(path, text)
    return article, markdown_include_problems(article.body)


def rebuilt(
    articles: Iterable[StoredArticle | CopiedArticle],
) -> dict[tuple[str, str], ParsedArticle]:
    """Rebuild what the parser gave stored articles (CPU-bound: call it in a thread).

    Args:
        articles: The stored articles.

    Returns:
        The parsed articles, by ``(path, blob SHA)``. One that only a parse of its file can
        rebuild, or whose rebuild fails, is left out: parsing the file then says why.
    """
    found: dict[tuple[str, str], ParsedArticle] = {}
    for article in articles:
        parsed = one_file(shown_path(article.path), article.parsed)
        if parsed is not None and not isinstance(parsed, Unparsable):
            found[article.path, article.blob_sha] = parsed
    return found


def shown_path(path: str) -> str:
    """A path as a job lists it: a name that is not valid UTF-8 gets replacement characters.

    Args:
        path: The file's path, maybe with surrogate escapes.

    Returns:
        A printable path.
    """
    return path.encode(errors="replace").decode()


def cut_articles(
    chunker: Chunker, articles: Mapping[str, ParsedArticle]
) -> tuple[dict[str, tuple[ArticleChunk, ...]], dict[str, str]]:
    """Cut articles into chunks (CPU-bound: call it in a thread).

    An article the chunker fails on is that file's problem, not the version's: it is left out
    and the others are cut (#430).

    Args:
        chunker: The configured chunker.
        articles: The articles to cut, by blob SHA.

    Returns:
        Their chunks, by blob SHA; and why each article the chunker failed on was left out.
    """
    chunks: dict[str, tuple[ArticleChunk, ...]] = {}
    failed: dict[str, str] = {}
    for sha, article in articles.items():
        cut = one_file(article.path, partial(_chunks_of, chunker, article))
        if isinstance(cut, Unparsable):
            failed[sha] = cut.reason
        else:
            chunks[sha] = cut
    return chunks, failed


def _chunks_of(chunker: Chunker, article: ParsedArticle) -> tuple[ArticleChunk, ...]:
    """Cut one article.

    Args:
        chunker: The configured chunker.
        article: The article.

    Returns:
        Its chunks.
    """
    return tuple(chunker.chunk(article))


def one_file[T](path: str, work: Callable[[], T]) -> T | Unparsable:
    """Parse, convert or chunk one file; an error is that file's problem, not the version's (#430).

    So is taking longer than ``MAX_FILE_SECONDS``: the work stops there.

    Running out of memory is not about one file: it is raised, and fails the import.

    Args:
        path: The file's repository path, for the log.
        work: The parse, the conversion or the cut.

    Returns:
        What ``work`` returned, or why it failed.

    Raises:
        MemoryError: ``work`` ran out of memory.
    """
    try:
        with time_limit():
            return work()
    except MemoryError:
        raise
    except FileTooSlowError as error:
        log.warning("%s %s", path, error)
        return Unparsable(reason=str(error))
    except Exception as error:  # one file's problem: listed on the job, the rest is imported
        log.warning("parsing or chunking %s failed", path, exc_info=True)
        return Unparsable(reason=f"could not be parsed or chunked: {type(error).__name__}")
