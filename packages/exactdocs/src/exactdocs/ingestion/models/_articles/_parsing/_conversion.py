"""Which files are converted to Markdown first, and the article a conversion makes."""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.ingestion.constants import CONVERTED_SUFFIXES
from exactdocs.ingestion.models._articles._parsing._article import (
    ParsedArticle,
    article_title,
    strip_invisible,
)
from exactdocs.ingestion.models._articles._parsing._images import image_paths


def needs_conversion(path: str) -> bool:
    """Tell whether an article is in another markup (reST, AsciiDoc, DocBook), not Markdown.

    Args:
        path: The article's repository path.

    Returns:
        True when a ``MarkupConverter`` writes it as Markdown first.
    """
    return path.lower().endswith(CONVERTED_SUFFIXES)


@dataclass(frozen=True, slots=True, kw_only=True)
class IncludeRefused:
    """A file requested by a markup include and the reason it could not be read."""

    reason: str
    """Why, in words for users (``not in the imported files``, ``too large``...)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ExpandedSource:
    """A Markdown article's text with the text of other files put in (``IncludeExpander``)."""

    text: str
    """The text to parse, front matter included."""
    problems: tuple[str, ...] = ()
    """The includes that were not read, and why; their directives stay in the text."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ConvertedArticle:
    """An article in another markup written as Markdown (``MarkupConverter``)."""

    body: str
    """The Markdown the chunker cuts and the reader shows."""
    problems: tuple[str, ...] = ()
    """What was not converted (unknown directives and roles, unread includes); imported anyway."""
    used: tuple[str, ...] = ()
    """What its text took from other files through the version's index (``MarkupIndexer``)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NotThisMarkup:
    """A file with a converter's suffix that is not in its markup (``pom.xml`` is no DocBook)."""

    reason: str
    """Why, in words for users (``not DocBook: root element <project>``); the file is skipped."""


type Conversion = ConvertedArticle | NotThisMarkup
"""What a ``MarkupConverter`` gives for one file: its Markdown, or why it is not in that markup."""


def converted_article(path: str, converted: ConvertedArticle) -> ParsedArticle:
    """Make the article of a converted file (another markup): its title is its first H1.

    It has no front matter, tags or description; its problems are the conversion's.

    Args:
        path: The file's repository path.
        converted: What the converter gave.

    Returns:
        The article.
    """
    body = strip_invisible(converted.body)
    return ParsedArticle(
        path=path,
        title=article_title(None, body, path),
        body=body,
        problems=converted.problems,
        images=image_paths(path, body),
    )


def converted_key(
    path: str,
    source: str,
    read: Sequence[tuple[str, str]],
    converter: str,
    used: Sequence[str] = (),
) -> str:
    """Key a converted article by everything its Markdown depends on, as a blob SHA would.

    A converted article's text depends on its path (relative links) and on every file
    its includes read, not only on its own bytes, and must never share a key with a Markdown
    file of the same bytes: chunk sets and stored contents are found by this key. Of a version's
    index only what the article took counts, so a change elsewhere leaves the other keys alone.

    Args:
        path: The article's repository path.
        source: Its text.
        read: ``(path, text)`` of every file the conversion read, in order.
        converter: The converter's version (``MarkupConverter.version``).
        used: What it took from other files (``ConvertedArticle.used``).

    Returns:
        A 64-character hex SHA-256, shaped like a SHA-256 git object ID.
    """
    digest = hashlib.sha256(b"exactdocs restructuredtext\0")
    for part in (converter, path, source, *(f"{p}\0{t}" for p, t in read), *used):
        digest.update(part.encode(errors="surrogatepass"))
        digest.update(b"\0")
    return digest.hexdigest()
