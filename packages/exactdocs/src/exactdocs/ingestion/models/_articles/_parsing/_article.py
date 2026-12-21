"""How one Markdown file becomes an article: its title, body, tags, description and images."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import PurePosixPath
from typing import Any

import yaml

from exactdocs.ingestion.constants._models import _ALWAYS_INVISIBLE, _FRONT_MATTER, _STRAY_JOINER
from exactdocs.ingestion.models._articles._parsing._front_matter import (
    checked_tags,
    front_matter_description,
    front_matter_reason,
    load_front_matter,
    malformed_front_matter_length,
)
from exactdocs.ingestion.models._articles._parsing._images import image_paths
from exactdocs.ingestion.models._articles._parsing._markdown import commonmark
from exactdocs.ingestion.models._articles._versions import git_blob_sha


def stored_front_matter_problems(
    path: str, content: str, front_matter: Mapping[str, Any], blob_sha: str
) -> tuple[str, ...] | None:
    """Return the malformed-front-matter note a parse of the file gave, from what was stored.

    ``content`` and ``front_matter`` are what ``parse_article`` gave the file whose git blob SHA
    is ``blob_sha``. Whether its front matter was malformed (it is then the start of the body,
    not Markdown to cut at) is not stored. It can be only when nothing was taken from the file
    and ``content`` starts with a block the YAML loader refuses. Then the file either was that
    text (its blob SHA says so: the front matter was malformed) or had a front matter that loaded
    to nothing (blank lines or comments) before it, and that block is Markdown (#228). ``None``
    when the blob SHA cannot tell them apart (the parser also strips invisible characters): only
    a parse of the file can.

    Args:
        path: The file's repository path.
        content: The stored body.
        front_matter: The stored front matter.
        blob_sha: The file's git blob SHA.

    Returns:
        The note (``()`` when there was none), or ``None`` when only a parse can tell.
    """
    if front_matter or not malformed_front_matter_length(content):
        return ()
    reparsed = parse_article(path, content)
    if reparsed.body != content or not reparsed.problems:
        return ()  # a mapping (so taken from a file) or not YAML front matter at all: Markdown
    return reparsed.problems if git_blob_sha(content.encode()) == blob_sha else None


def strip_invisible(text: str) -> str:
    """Remove invisible and control characters (see ``_ALWAYS_INVISIBLE``); change nothing else.

    Args:
        text: Untrusted text.

    Returns:
        The text without them.
    """
    return _STRAY_JOINER.sub("", _ALWAYS_INVISIBLE.sub(lambda m: m["flag"] or "", text))


@dataclass(frozen=True, slots=True, kw_only=True)
class ParsedArticle:
    """An article ready to store: clean Markdown body plus what the front matter said."""

    path: str
    """The file's repository path."""
    title: str
    """The front-matter ``title``, else the first H1, else the file name without its extension."""
    body: str
    """The Markdown after the front matter (all of it when the front matter is malformed)."""
    tags: tuple[str, ...] = ()
    """The normalized front-matter tags."""
    description: str | None = None
    """The front-matter ``description``, if it is text."""
    front_matter: dict[str, Any] = field(default_factory=dict)
    """The front matter as loaded; empty when there is none or it is malformed."""
    problems: tuple[str, ...] = ()
    """Notes on the front matter: the article is imported anyway."""
    images: tuple[str, ...] = ()
    """Repository paths of the images the body references by a relative link (``image_paths``)."""


def parse_article(path: str, source: str) -> ParsedArticle:
    """Parse one ``.md`` / ``.mdx`` file.

    The title is the front-matter ``title``, else the first H1, else the file name without its
    extension. Malformed front matter does not fail the article: it stays in the body, the
    metadata is empty and the reason is listed in ``problems``. A leading ``---`` block that is
    not a mapping (a thematic break around prose) is just body text, with no problem.

    Args:
        path: The file's repository path.
        source: The file's text.

    Returns:
        The article.
    """
    text = strip_invisible(source)
    front_matter: dict[str, Any] = {}
    problems: list[str] = []
    body = text
    if match := _FRONT_MATTER.match(text):
        try:
            loaded = load_front_matter(match["yaml"] or "")
        except (yaml.YAMLError, RecursionError, ValueError) as error:
            problems.append(f"malformed front matter: {front_matter_reason(error)}")
        else:
            if loaded is None or isinstance(loaded, dict):
                front_matter = loaded or {}
                body = text[match.end() :]

    declared_tags, declared_problems = checked_tags(front_matter)
    return ParsedArticle(
        path=path,
        title=article_title(front_matter.get("title"), body, path),
        body=body,
        tags=declared_tags,
        description=front_matter_description(front_matter),
        front_matter=front_matter,
        problems=(*problems, *declared_problems),
        images=image_paths(path, body),
    )


def article_title(declared: object, body: str, path: str) -> str:
    """Pick an article's title.

    Args:
        declared: The front-matter ``title``, whatever its type.
        body: The Markdown body.
        path: The file's repository path.

    Returns:
        The declared title if it is text, else the first H1, else the file name's stem.
    """
    if isinstance(declared, str) and declared.strip():
        return declared.strip()
    tokens = commonmark.parse(body)
    for opening, inline in pairwise(tokens):
        if opening.type == "heading_open" and opening.tag == "h1":
            heading = "".join(
                child.content
                for child in inline.children or []
                if child.type in {"text", "code_inline"}
            ).strip()
            if heading:
                return heading
    return PurePosixPath(path).stem
