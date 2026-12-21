"""Pure ingestion logic: git URL parsing and article parsing (front matter, title, invisibles).

Parsing covers front matter, the title rule and removal of invisible characters. Nothing here
touches the filesystem or evaluates content. ``.mdx`` is plain Markdown: JSX, ``import`` and
``export`` lines stay in the body as text and are never executed.

The models not cut into topic modules yet, behind the package's re-exports (#886 cuts them).
"""

import hashlib
import math
import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from html import escape
from html.parser import HTMLParser
from io import BytesIO
from itertools import pairwise
from pathlib import PurePosixPath
from typing import Any, NoReturn
from urllib.parse import unquote, urlsplit
from xml.parsers import expat

import yaml
from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.token import Token

from exactdocs.ingestion.constants import (
    CONVERTED_SUFFIXES,
    INSTRUCTION_FILE_NAMES,
    LOGO_FILES,
    LOGO_TYPES,
    MAX_IMAGES_PER_ARTICLE,
    MAX_INSTRUCTION_DIRS,
    MAX_LOGO_BYTES,
    MAX_LOGO_PIXELS,
    MAX_LOGO_SIDE,
    MAX_LOGO_SVG_ELEMENTS,
    MAX_MARKUP_REASON,
    MAX_README_LOGOS,
    MAX_RENAMES,
    MIN_LOGO_SIDE,
    README_DESCRIPTION_MAX,
    README_TITLE_MAX,
    RESTRUCTUREDTEXT_SUFFIXES,
    SOURCE_MISMATCH,
)
from exactdocs.ingestion.constants._chunker import _ADMONITION_MARKER, _CODE_INDENT
from exactdocs.ingestion.constants._models import (
    _ALWAYS_INVISIBLE,
    _BADGE_SOURCES,
    _FRONT_MATTER,
    _GITHUB_RAW_HOSTS,
    _JPEG_FRAMES,
    _JPEG_LENGTH_FIELD,
    _JPEG_MARKER,
    _JPEG_SIZE_SEGMENT,
    _JPEG_STANDALONE,
    _JPEG_STOP,
    _LOGO_NAME,
    _LOGO_WORDS,
    _MARKDOWN_INCLUDE,
    _MAX_IMAGE_DEPTH,
    _MAX_LOGO_SOURCE,
    _MAX_RAW_TAGS,
    _NO_ALIASES,
    _PNG_HEADER,
    _PNG_SIGNATURE,
    _README_LABEL,
    _README_LOGO_TOKENS,
    _README_NAV_CHARS,
    _SCHEME,
    _SCP_LIKE,
    _STRAY_JOINER,
    _SVG_ELEMENTS,
    _SVG_NAMESPACE,
    _UNSAFE_CSS,
    _VP8L_SIGNATURE,
    _WEBP_HEADER,
    _XLINK_NAMESPACE,
    _XML_NAMESPACE,
)
from exactdocs.ingestion.kinds import RefKind, VersionOrigin
from exactdocs.ingestion.models._articles._images import ImportedImage, sniff_image
from exactdocs.ingestion.models._articles._imported import ImportedArticle
from exactdocs.ingestion.models._articles._instructions import (
    ImportedInstruction,
)
from exactdocs.ingestion.models._articles._readme import ReadmeSummary
from exactdocs.ingestion.models._articles._renames import GitRename
from exactdocs.ingestion.models._articles._tags import (
    ImportedTags,
    TagRule,
    imported_tags,
)
from exactdocs.ingestion.models._jobs._problems import ProblemCode
from exactdocs.ingestion.models._libraries._records import ImportSource
from exactdocs.ingestion.models._sources._chunking import ChunkingConfig
from exactdocs.ingestion.models._sources._git._urls import RepositoryHost, RepositoryUrl
from exactdocs.ingestion.models._sources._selection import PathSelection
from exactdocs.ingestion.models._sources._sync._triggers import AutoSync
from exactdocs.ingestion.models._sources._versions import ImportedRef
from exactdocs_kernel import MAX_TAGS, normalize_tag


class NotJsonSafeError(ValueError):
    """Front matter holds values that cannot be stored as standard JSON."""

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "values must be text, numbers, booleans, null, lists or maps with text keys"
        )


class _FrontMatterLoader(yaml.SafeLoader):
    """Safe YAML loader without anchors and aliases and with dates kept as text.

    Aliases would let a few hundred bytes expand into gigabytes once the metadata is serialised
    (and make it recursive), so they are rejected while the document is composed.
    """

    def compose_node(self, parent: yaml.Node | None, index: object) -> yaml.Node | None:
        """Compose a node, refusing anchors and aliases.

        Args:
            parent: The node being composed around it, if any.
            index: Its key or position in ``parent``.

        Returns:
            The composed node.

        Raises:
            MarkedYAMLError: The document uses an anchor or an alias.
        """
        event = self.peek_event()
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
            raise yaml.MarkedYAMLError(problem=_NO_ALIASES, problem_mark=event.start_mark)
        return super().compose_node(parent, index)


_FrontMatterLoader.yaml_implicit_resolvers = {
    first: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


# markdown-it calls every block rule with ``silent`` positional.
def admonition_block(state: StateBlock, start: int, end: int, silent: bool) -> bool:  # ruff: ignore[boolean-annotated-positional-parameter]
    """Parse a MkDocs ``!!!`` admonition: its marker line, then the lines indented four more.

    The body ends at the first non-blank line indented less; it is parsed as nested blocks, so the
    admonition is one top-level block. Like a paragraph, it cannot interrupt one.

    Args:
        state: markdown-it's block state.
        start: The line that may open an admonition.
        end: One past the last line this rule may take.
        silent: Only tell whether one starts here.

    Returns:
        True when an admonition starts at ``start``.
    """
    marker = state.src[state.bMarks[start] + state.tShift[start] : state.eMarks[start]]
    code = state.sCount[start] - state.blkIndent >= _CODE_INDENT  # an indented code block
    if code or not _ADMONITION_MARKER.match(marker):
        return False
    if silent:
        return True
    indent, last = state.blkIndent + _CODE_INDENT, start
    for line in range(start + 1, end):
        if not state.isEmpty(line):
            if state.sCount[line] < indent:
                break
            last = line
    state.push("admonition_open", "div", 1).map = [start, last + 1]
    saved = state.blkIndent, state.lineMax
    state.blkIndent, state.lineMax = indent, last + 1
    state.md.block.tokenize(state, start + 1, last + 1)
    state.blkIndent, state.lineMax = saved
    state.push("admonition_close", "div", -1)
    state.line = last + 1
    return True


_markdown = MarkdownIt("commonmark")
_readme_markdown = MarkdownIt("commonmark").enable("table")  # a table is not a description
_include_markdown = MarkdownIt("commonmark")  # an admonition body is prose, so includes count
_include_markdown.block.ruler.before("paragraph", "admonition", admonition_block)


def malformed_front_matter_length(body: str) -> int:
    """Length of the broken front-matter block ``parse_article`` left at the start of ``body``.

    Args:
        body: An article's body.

    Returns:
        The block's length in characters; 0 when the body does not start with one.
    """
    match = _FRONT_MATTER.match(body)
    return match.end() if match else 0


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
            loaded = _load_front_matter(match["yaml"] or "")
        except (yaml.YAMLError, RecursionError, ValueError) as error:
            problems.append(f"malformed front matter: {_reason(error)}")
        else:
            if loaded is None or isinstance(loaded, dict):
                front_matter = loaded or {}
                body = text[match.end() :]

    declared_tags, declared_problems = _declared(front_matter)
    return ParsedArticle(
        path=path,
        title=_title(front_matter.get("title"), body, path),
        body=body,
        tags=declared_tags,
        description=_description(front_matter),
        front_matter=front_matter,
        problems=(*problems, *declared_problems),
        images=image_paths(path, body),
    )


def markdown_include_problems(body: str) -> tuple[str, ...]:
    """List the markdown-include targets left unexpanded in an article's prose.

    Fenced, indented and inline code are examples rather than include directives. A repeated
    target produces one problem, and each reason stays within the common markup-reason limit.

    Args:
        body: The article's Markdown body.

    Returns:
        One problem per distinct include target, in document order.
    """
    if "{!" not in body:
        return ()
    targets = dict.fromkeys(
        target
        for token in _include_markdown.parse(body)
        if token.type == "inline"
        for child in token.children or ()
        if child.type == "text"
        for match in _MARKDOWN_INCLUDE.finditer(child.content)
        if (target := match["target"].strip())
    )
    problems = []
    for target in targets:
        reason = f"unexpanded Markdown include: {target}"
        problems.append(
            reason if len(reason) <= MAX_MARKUP_REASON else reason[: MAX_MARKUP_REASON - 1] + "…"
        )
    return tuple(problems)


def _declared(front_matter: Mapping[str, Any]) -> tuple[tuple[str, ...], list[str]]:
    """Return the tags a parsed front matter declares, and the notes on its title and tags.

    Args:
        front_matter: The loaded front matter.

    Returns:
        The normalized tags, and the notes.
    """
    problems: list[str] = []
    declared = front_matter.get("title")
    if declared is not None and not isinstance(declared, str):
        problems.append("front matter title must be text")
    tags, tag_problems = front_matter_tags(front_matter)
    return tags, [*problems, *tag_problems]


def _description(front_matter: Mapping[str, Any]) -> str | None:
    """Take the front-matter ``description`` if it is text.

    Args:
        front_matter: The loaded front matter.

    Returns:
        The description, or None.
    """
    description = front_matter.get("description")
    return description if isinstance(description, str) else None


def front_matter_tags(front_matter: Mapping[str, Any]) -> tuple[tuple[str, ...], list[str]]:
    """Return the normalized tags a front matter declares, and what was wrong with them.

    ``tags`` is a list or a comma-separated string; invalid items are dropped, at most
    ``MAX_TAGS`` kept. Pure, so the tags of a stored article can be derived again from its
    stored front matter (re-tagging without a fetch).

    Args:
        front_matter: The loaded or stored front matter.

    Returns:
        The tags, and the notes on what was ignored.
    """
    problems: list[str] = []
    tags = front_matter.get("tags")
    if isinstance(tags, str):
        tags = tags.split(",")
    if tags is not None and not isinstance(tags, list):
        problems.append("front matter tags must be a list or a string")
        tags = []
    tags = tags or []
    if not all(isinstance(tag, str) for tag in tags):
        problems.append("front matter tags must be text; other items were ignored")
    named = [tag for tag in tags if isinstance(tag, str) and tag.strip()]
    skipped = max(0, len(named) - _MAX_RAW_TAGS)  # not even normalized: bounded work
    normalized = [normalize_tag(tag) for tag in named[:_MAX_RAW_TAGS]]
    if (invalid := normalized.count(None) + skipped) or len(set(normalized)) > MAX_TAGS:
        problems.append(f"front matter tags: {invalid} invalid ignored, at most {MAX_TAGS} kept")
    return tuple(dict.fromkeys(t for t in normalized if t))[:MAX_TAGS], problems


def image_paths(article_path: str, body: str) -> tuple[str, ...]:
    """Repository paths of the images ``![](src)`` of a Markdown body points at, first-seen order.

    Mirrors the web renderer's ``repoPath``: ``src`` is resolved against the article's folder (a
    leading ``/`` means the repository root), query and fragment are dropped, a path that leaves
    the repository, has a scheme (``https:``, ``data:``), starts with ``//`` or holds a control
    character, a backslash or a ``.git`` segment is ignored. At most ``MAX_IMAGES_PER_ARTICLE``.

    Args:
        article_path: The article's repository path.
        body: Its Markdown body.

    Returns:
        The image paths.
    """
    found: dict[str, None] = {}
    if "![" not in body:  # every image, inline or by reference, starts so: skip the parse
        return ()
    for token in _markdown.parse(body):
        for child in token.children or ():
            if child.type != "image" or len(found) >= MAX_IMAGES_PER_ARTICLE:
                continue
            if path := _resolve(article_path, str(child.attrGet("src") or "").strip()):
                found[path] = None
    return tuple(found)


def _resolve(article_path: str, src: str) -> str | None:
    """Resolve an image's ``src`` against its article's folder.

    Args:
        article_path: The article's repository path.
        src: The image's ``src``, trimmed.

    Returns:
        The image's repository path, or None when it is ignored.
    """
    if _SCHEME.match(src) or src.startswith("//"):
        return None
    target = unquote(re.split(r"[?#]", src, maxsplit=1)[0])
    if not target or "\\" in target or not target.isprintable():
        return None
    parts = [] if target.startswith("/") else article_path.split("/")[:-1]
    for part in target.split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part not in {".", ""}:
            parts.append(part)
    if not parts or len(parts) > _MAX_IMAGE_DEPTH or any(p.lower() == ".git" for p in parts):
        return None
    return "/".join(parts)


def _load_front_matter(text: str) -> object:
    """Load YAML front matter with ``_FrontMatterLoader``.

    Args:
        text: The YAML between the ``---`` lines.

    Returns:
        What it loads to.

    Raises:
        NotJsonSafeError: It holds a value standard JSON cannot.
    """
    loader = _FrontMatterLoader(text)
    try:
        loaded = loader.get_single_data()
    finally:
        loader.dispose()
    if not _is_json_safe(loaded):
        raise NotJsonSafeError
    return loaded


def _is_json_safe(value: object) -> bool:
    """Tell whether standard JSON can hold it (no bytes, sets, dates, NaN or Infinity).

    Args:
        value: A loaded YAML value.

    Returns:
        True when it can be stored as JSON.
    """
    match value:
        case None | bool() | str() | int():
            return True
        case float():
            return math.isfinite(value)
        case list():
            return all(_is_json_safe(item) for item in value)
        case dict():
            return all(isinstance(k, str) and _is_json_safe(v) for k, v in value.items())
        case _:
            return False


def _reason(error: Exception) -> str:
    """Say what is wrong and where, without echoing the file's content.

    Args:
        error: Why the front matter did not load.

    Returns:
        The reason, with the line for a YAML error.
    """
    if isinstance(error, yaml.MarkedYAMLError) and error.problem_mark:
        # +2: the front matter starts on line 2 (after the opening ---), marks are 0-based
        where = f"at line {error.problem_mark.line + 2}"
        return f"{_NO_ALIASES} {where}" if error.problem == _NO_ALIASES else f"invalid YAML {where}"
    return str(error) if isinstance(error, ValueError) else "invalid YAML"


def _title(declared: object, body: str, path: str) -> str:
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
    tokens = _markdown.parse(body)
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


def needs_conversion(path: str) -> bool:
    """Tell whether an article is in another markup (reStructuredText, AsciiDoc), not Markdown.

    Args:
        path: The article's repository path.

    Returns:
        True when a ``MarkupConverter`` writes it as Markdown first.
    """
    return path.lower().endswith(CONVERTED_SUFFIXES)


def is_restructuredtext(path: str) -> bool:
    """Tell whether an article is reStructuredText (``.rst``, ``.txt``), not Markdown.

    Args:
        path: The article's repository path.

    Returns:
        True for a reStructuredText article.
    """
    return path.lower().endswith(RESTRUCTUREDTEXT_SUFFIXES)


@dataclass(frozen=True, slots=True, kw_only=True)
class IncludeRefused:
    """A file requested by a markup include and the reason it could not be read."""

    reason: str
    """Why, in words for users (``not in the imported files``, ``too large``...)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ConvertedArticle:
    """An article in another markup written as Markdown (``MarkupConverter``)."""

    body: str
    """The Markdown the chunker cuts and the reader shows."""
    problems: tuple[str, ...] = ()
    """What was not converted (unknown directives and roles, unread includes); imported anyway."""


def converted_article(path: str, converted: ConvertedArticle) -> ParsedArticle:
    """Make the article of a converted file (reStructuredText, AsciiDoc): its title is its first H1.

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
        title=_title(None, body, path),
        body=body,
        problems=converted.problems,
        images=image_paths(path, body),
    )


def converted_key(path: str, source: str, read: Sequence[tuple[str, str]], converter: str) -> str:
    """Key a converted article by everything its Markdown depends on, as a blob SHA would.

    A converted article's text depends on its path (relative links) and on every file
    its includes read, not only on its own bytes, and must never share a key with a Markdown
    file of the same bytes: chunk sets and stored contents are found by this key.

    Args:
        path: The article's repository path.
        source: Its text.
        read: ``(path, text)`` of every file the conversion read, in order.
        converter: The converter's version (``MarkupConverter.version``).

    Returns:
        A 64-character hex SHA-256, shaped like a SHA-256 git object ID.
    """
    digest = hashlib.sha256(b"exactdocs restructuredtext\0")
    for part in (converter, path, source, *(f"{p}\0{t}" for p, t in read)):
        digest.update(part.encode(errors="surrogatepass"))
        digest.update(b"\0")
    return digest.hexdigest()


def readme_summary(source: str) -> ReadmeSummary:
    """Take the title and the first paragraph after it from untrusted README text.

    The title is the first H1, Markdown or HTML: its text, or its image's ``alt`` when it is a
    logo. Without one it is the ``alt`` of the image the file opens with (before any heading or
    text, and not a badge), as in READMEs that start with a centered logo. A lower heading is a
    section, never the title: without both the title is ``None`` (the caller falls back to the
    repository name).

    Run through ``parse_article`` first, so invisible characters and front matter are gone. Only
    plain text is kept (no markup, images or HTML), whitespace is collapsed and the values are
    cut to ``README_TITLE_MAX`` / ``README_DESCRIPTION_MAX``. Paragraphs inside lists or quotes,
    paragraphs with no text (badges, images) and nav lines (links, alone or after short labels
    such as ``Documentation:``) are skipped. Without a title the first paragraph of the file is
    used.

    The images at its top that say "logo" are kept as ``logos`` (see ``readme_logos``).

    Args:
        source: The README's text.

    Returns:
        The title, the description and the logo images found.
    """
    tokens = _readme_markdown.parse(parse_article("README.md", source).body)
    title, start = _readme_title(tokens)
    if title is not None:
        title = title[:README_TITLE_MAX].rstrip()
    description = None
    for index in range(start, len(tokens)):
        if (
            tokens[index].type == "paragraph_open"
            and tokens[index].level == 0
            and (text := _inline_text(tokens[index + 1], skip_link_only=True))
        ):
            description = text[:README_DESCRIPTION_MAX].rstrip()
            break
    return ReadmeSummary(title=title, description=description, logos=readme_logos(tokens))


type _HeadEvent = tuple[str, str, str]
"""``("h1", title, "")``, ``("img", alt, src)`` or ``("text", "", "")``, in document order."""


class _HtmlHead(HTMLParser):
    """Turn README HTML into ``_HeadEvent``s: each ``<h1>``, image and piece of visible text."""

    def __init__(self) -> None:
        """Start with no events, outside any ``<h1>``; character references are decoded."""
        super().__init__(convert_charrefs=True)
        self.events: list[_HeadEvent] = []
        self._h1: list[str] | None = None  # the text of the open <h1>
        self._h1_alt = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Open an ``<h1>``, or note an image: inside an ``<h1>`` its ``alt`` names the heading.

        Args:
            tag: The tag's name, lowercased.
            attrs: Its attributes.
        """
        values = {name: value or "" for name, value in attrs}
        if tag == "h1":
            self._h1, self._h1_alt = [], ""
        elif tag == "img" and self._h1 is not None:
            self._h1_alt = self._h1_alt or values.get("alt", "")
        elif tag == "img":
            self.events.append(("img", values.get("alt", ""), values.get("src", "")))

    def handle_endtag(self, tag: str) -> None:
        """Close an ``<h1>``: its text, else its image's ``alt``; empty, it is plain text.

        Args:
            tag: The tag's name, lowercased.
        """
        if tag == "h1" and self._h1 is not None:
            text = " ".join("".join(self._h1).split()) or _logo_name(self._h1_alt)
            self.events.append(("h1", text, "") if text else ("text", "", ""))
            self._h1 = None

    def handle_data(self, data: str) -> None:
        """Collect the text of the open ``<h1>``, or note visible text.

        Args:
            data: Text between tags.
        """
        if self._h1 is not None:
            self._h1.append(data)
        elif data.strip():
            self.events.append(("text", "", ""))


def _html_events(html: str) -> list[_HeadEvent]:
    """Parse a piece of README HTML; an ``<h1>`` left open still counts.

    Args:
        html: An HTML block or inline tag.

    Returns:
        Its events, in order.
    """
    parser = _HtmlHead()
    parser.feed(html)
    parser.close()
    parser.handle_endtag("h1")
    return parser.events


def _head_events(tokens: Sequence[Token]) -> Iterator[tuple[int, _HeadEvent]]:
    """Walk a README's blocks as the events that decide its title, each with its token index.

    Args:
        tokens: The parsed README.

    Yields:
        The index of the block and one of its events.
    """
    for index, token in enumerate(tokens):
        match token.type:
            case "heading_open" if token.tag == "h1":
                inline = tokens[index + 1]
                text = _inline_text(inline) or _logo_name(_image_alt(inline))
                yield index, ("h1", text, "") if text else ("text", "", "")
            case "heading_open" | "fence" | "code_block":
                yield index, ("text", "", "")
            case "html_block":
                for event in _html_events(token.content):
                    yield index, event
            case "inline" if tokens[index - 1].type == "paragraph_open":
                for event in _inline_events(token):
                    yield index - 1, event
            case _:
                pass


def _inline_events(inline: Token) -> Iterator[_HeadEvent]:
    """The events of a paragraph's text: its images, inline HTML and visible text.

    Args:
        inline: The paragraph's inline token.

    Yields:
        Its events, in order.
    """
    for child in inline.children or []:
        match child.type:
            case "image":
                yield "img", child.content, str(child.attrs.get("src", ""))
            case "html_inline":
                yield from _html_events(child.content)
            case "text" | "code_inline" if child.content.strip():
                yield "text", "", ""
            case _:
                pass


def _readme_title(tokens: Sequence[Token]) -> tuple[str | None, int]:
    """Find a README's title: its first H1, else the logo it opens with.

    Args:
        tokens: The parsed README.

    Returns:
        The title (``None`` if there is none) and the index of the block it came from (0 then).
    """
    logo: tuple[str, int] | None = None
    first_image, text_seen = True, False
    for index, (kind, value, source) in _head_events(tokens):
        match kind:
            case "h1":
                return value, index
            case "img":
                if first_image and not text_seen and not _is_badge(source):
                    name = _logo_name(value)
                    logo = (name, index) if name else None
                first_image = False
            case _:
                text_seen = True
    return logo if logo is not None else (None, 0)


def _image_alt(inline: Token) -> str:
    """The ``alt`` of the first image of an inline token, Markdown or an HTML ``<img>``.

    Args:
        inline: An inline token, such as a heading's.

    Returns:
        The ``alt`` text; empty when there is no image.
    """
    for child in inline.children or []:
        if child.type == "image":
            return child.content
        if child.type == "html_inline":
            for kind, alt, _ in _html_events(child.content):
                if kind == "img":
                    return alt
    return ""


def _logo_name(alt: str) -> str:
    """The project name an image's ``alt`` gives: without "logo" or "banner", collapsed.

    Args:
        alt: The image's ``alt`` text.

    Returns:
        The name; empty when nothing is left.
    """
    return " ".join(_LOGO_WORDS.sub(" ", alt).split()).strip(" -|:")


def _is_badge(source: str) -> bool:
    """Tell a badge image (CI status, package version) by its source.

    Args:
        source: The image's ``src``.

    Returns:
        True for a badge.
    """
    lowered = source.lower()
    return any(part in lowered for part in _BADGE_SOURCES)


def _inline_text(inline: Token, *, skip_link_only: bool = False) -> str:
    """Join the visible text of an inline token, collapsing whitespace.

    With ``skip_link_only`` text that is nothing but links (a nav bar), each line alone or after
    a short label (``Documentation: <link>``), gives ``""``.

    Args:
        inline: An inline token.
        skip_link_only: Give ``""`` for text that is nothing but links.

    Returns:
        The text, whitespace collapsed.
    """
    words, outside, in_link, links = [], [], False, False
    for child in inline.children or []:
        match child.type:
            case "link_open":
                in_link = links = True
            case "link_close":
                in_link = False
            case "softbreak" | "hardbreak":
                words.append(" ")
                outside.append("\n")
            case "text" | "code_inline":
                words.append(child.content)
                if not in_link:
                    outside.append(child.content)
    if skip_link_only:
        rest = "".join(outside)
        if links:
            rest = _README_LABEL.sub("", rest)
        if not rest.strip(_README_NAV_CHARS):
            return ""
    return " ".join("".join(words).split())


@dataclass(frozen=True, slots=True, kw_only=True)
class FetchedFile:
    """One file of a commit read on its own: its bytes, nothing (absent), or why it was not read."""

    data: bytes | None = None
    """The file's bytes; ``None`` when it is absent or was not read."""
    problem: str | None = None
    """Why it was not read; ``None`` when it was, or is absent."""
    code: ProblemCode | None = None
    """The problem's kind, when the reader names one (``TOO_LARGE``, ``NOT_A_FILE``)."""


# ---------------------------------------------------------------- project logos (#504)


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectLogo:
    """A library's logo as an import found it: a checked raster image or a cleaned SVG."""

    path: str
    """The repository path it was read from."""
    content_type: str
    """Its media type, one of ``LOGO_TYPES``."""
    data: bytes = field(repr=False)
    """Its bytes: the file's for a raster image, the cleaned document for an SVG."""


def readme_logos(tokens: Sequence[Token]) -> tuple[str, ...]:
    """Find the logo images at the top of a parsed README: the ``src`` of each, in order.

    The top is what comes before the first heading below H1 (a section starts there), within the
    first ``_README_LOGO_TOKENS`` tokens. An image there is a logo when its ``src`` or ``alt``
    says "logo" (``_LOGO_NAME``) and it is not a badge. Markdown images and HTML ``<img>`` count,
    also inside an ``<h1>``, a link or a ``<picture>``. A blank or overlong ``src`` is skipped.

    Args:
        tokens: The parsed README.

    Returns:
        At most ``MAX_README_LOGOS`` sources, as written, first seen first.
    """
    found: dict[str, None] = {}
    for token in tokens[:_README_LOGO_TOKENS]:
        if token.type == "heading_open" and token.tag != "h1":
            break
        match token.type:
            case "html_block":
                images = _html_images(token.content)
            case "inline":
                images = _inline_images(token)
            case _:
                continue
        for alt, src in images:
            source = src.strip()
            if (
                source
                and len(source) <= _MAX_LOGO_SOURCE
                and not _is_badge(source)
                and (_LOGO_NAME.search(source) or _LOGO_NAME.search(alt))
            ):
                found[source] = None
    return tuple(found)[:MAX_README_LOGOS]


class _HtmlImages(HTMLParser):
    """Collect every ``<img>`` of a piece of README HTML as ``(alt, src)``, in order."""

    def __init__(self) -> None:
        """Start with no images; character references are decoded."""
        super().__init__(convert_charrefs=True)
        self.images: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Note an image's ``alt`` and ``src``.

        Args:
            tag: The tag's name, lowercased.
            attrs: Its attributes.
        """
        if tag == "img":
            values = {name: value or "" for name, value in attrs}
            self.images.append((values.get("alt", ""), values.get("src", "")))


def _html_images(html: str) -> list[tuple[str, str]]:
    """List the images of a piece of README HTML.

    Args:
        html: An HTML block or inline tag.

    Returns:
        ``(alt, src)`` of each ``<img>``, in order.
    """
    parser = _HtmlImages()
    parser.feed(html)
    parser.close()
    return parser.images


def _inline_images(inline: Token) -> list[tuple[str, str]]:
    """List the images of a paragraph's or heading's text: Markdown images and inline ``<img>``.

    Args:
        inline: The inline token.

    Returns:
        ``(alt, src)`` of each image, in order.
    """
    images: list[tuple[str, str]] = []
    for child in inline.children or []:
        if child.type == "image":
            images.append((child.content, str(child.attrs.get("src", ""))))
        elif child.type == "html_inline":
            images += _html_images(child.content)
    return images


def logo_candidates(sources: Sequence[str], repository: RepositoryUrl) -> tuple[str, ...]:
    """List the repository paths a library's logo is looked for at, the likeliest first.

    First the README's logo images (``ReadmeSummary.logos``): a relative ``src`` resolves against
    the repository's root, as the README's own images do. An absolute URL counts only when it
    points into the library's own GitHub repository (``raw.githubusercontent.com/<owner>/<repo>/
    <ref>/<path>``, ``github.com/<owner>/<repo>/raw/<ref>/<path>`` or ``.../blob/...``): it then
    names ``<path>`` of the imported commit, whatever ref the URL names, and the URL itself is
    never fetched. Then ``LOGO_FILES``. No path is listed twice.

    Args:
        sources: The README's logo sources.
        repository: The library's repository.

    Returns:
        The paths, in the order they are tried.
    """
    paths: dict[str, None] = {}
    for source in sources[:MAX_README_LOGOS]:
        if path := _logo_path(source, repository):
            paths[path] = None
    paths.update(dict.fromkeys(LOGO_FILES))
    return tuple(paths)


def _logo_path(source: str, repository: RepositoryUrl) -> str | None:
    """Turn a README logo's ``src`` into a repository path (see ``logo_candidates``).

    Args:
        source: The image's ``src``.
        repository: The library's repository.

    Returns:
        The path, or ``None`` when the image is not a file of the repository.
    """
    if not _SCHEME.match(source) and not source.startswith("//"):
        return _resolve("README.md", source)
    if repository.host_kind is not RepositoryHost.GITHUB:
        return None
    try:
        url = urlsplit(source)
        host = (url.hostname or "").lower()
    except ValueError:  # a malformed host or port
        return None
    if url.scheme.lower() not in {"https", "http"} or host not in _GITHUB_RAW_HOSTS:
        return None
    segments = [part for part in url.path.split("/") if part]
    if "/".join(["", *(unquote(s) for s in segments[:2])]).lower() != repository.library_id:
        return None
    return _github_file(segments[2:], raw_host=host == "raw.githubusercontent.com")


def _github_file(segments: Sequence[str], *, raw_host: bool) -> str | None:
    """Read the file path out of a GitHub URL's segments after ``/<owner>/<repo>``.

    Args:
        segments: ``<ref>/<path>`` on the raw host, ``raw|blob/<ref>/<path>`` on github.com.
        raw_host: Whether the URL is on ``raw.githubusercontent.com``.

    Returns:
        The repository path, or ``None`` when the URL names no file.
    """
    rest = list(segments)
    if not raw_host:
        if rest[:1] not in (["raw"], ["blob"]):
            return None
        rest = rest[1:]
    # The ref: `refs/heads/<name>` or `refs/tags/<name>` take three segments, a bare name one.
    rest = rest[3:] if rest[:1] == ["refs"] else rest[1:]
    return _resolve("README.md", "/" + "/".join(rest)) if rest else None


def pick_logo(candidates: Sequence[str], found: Mapping[str, FetchedFile]) -> ProjectLogo | None:
    """Take the first candidate the commit has that ``check_logo`` keeps.

    Args:
        candidates: The paths, in the order they are tried (``logo_candidates``).
        found: What was read of them, by path; a path the commit lacks is left out.

    Returns:
        The logo, or ``None`` when no candidate is one.
    """
    for path in candidates:
        file = found.get(path)
        if file is None or file.data is None:
            continue
        if (checked := check_logo(file.data)) is not None:
            content_type, data = checked
            return ProjectLogo(path=path, content_type=content_type, data=data)
    return None


def check_logo(data: bytes) -> tuple[str, bytes] | None:
    """Tell whether a file can be a library's logo, and what of it to keep.

    The type is sniffed from the bytes and must be one of ``LOGO_TYPES``; the file has at most
    ``MAX_LOGO_BYTES``. A PNG, JPEG or WebP is kept as it is when its header says it is
    ``MIN_LOGO_SIDE`` to ``MAX_LOGO_SIDE`` pixels on each side and at most ``MAX_LOGO_PIXELS`` in
    all (nothing is decoded). An SVG is kept as ``clean_svg`` rewrites it.

    Args:
        data: The file's bytes.

    Returns:
        The media type and the bytes to keep; ``None`` when the file is no usable logo.
    """
    if not data or len(data) > MAX_LOGO_BYTES:
        return None
    content_type = sniff_image(data)
    if content_type == "image/svg+xml":
        cleaned = clean_svg(data)
        return None if cleaned is None else (content_type, cleaned)
    if content_type is None or content_type not in LOGO_TYPES:
        return None
    if (size := image_size(data)) is None:
        return None
    width, height = size
    fits = (
        min(width, height) >= MIN_LOGO_SIDE
        and max(width, height) <= MAX_LOGO_SIDE
        and width * height <= MAX_LOGO_PIXELS
    )
    return (content_type, data) if fits else None


def image_size(data: bytes) -> tuple[int, int] | None:
    """Read a PNG's, JPEG's or WebP's width and height from its header, without decoding it.

    Args:
        data: The file's bytes.

    Returns:
        Width and height in pixels; ``None`` for another format or a header that says none.
    """
    if data.startswith(_PNG_SIGNATURE):
        if len(data) < _PNG_HEADER or data[12:16] != b"IHDR":
            return None
        return int.from_bytes(data[16:20]), int.from_bytes(data[20:24])
    if data.startswith(b"\xff\xd8"):
        return _jpeg_size(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return _webp_size(data)
    return None


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    """Walk a JPEG's segments up to its frame header, which holds the size.

    Each step moves forward, so the walk ends within the file.

    Args:
        data: The file's bytes, starting with the start-of-image marker.

    Returns:
        Width and height; ``None`` when the file ends, or its scan starts, before a frame header.
    """
    at = 2
    while at + 4 <= len(data):
        if data[at] != _JPEG_MARKER:
            return None
        marker = data[at + 1]
        if marker == _JPEG_MARKER:  # a fill byte
            at += 1
            continue
        if marker in _JPEG_STANDALONE:
            at += 2
            continue
        length = int.from_bytes(data[at + 2 : at + 4])
        if marker in _JPEG_FRAMES:
            if length < _JPEG_SIZE_SEGMENT or at + 9 > len(data):
                return None
            return int.from_bytes(data[at + 7 : at + 9]), int.from_bytes(data[at + 5 : at + 7])
        if marker in _JPEG_STOP or length < _JPEG_LENGTH_FIELD:
            return None
        at += 2 + length
    return None


def _webp_size(data: bytes) -> tuple[int, int] | None:
    """Read a WebP's size from its first chunk: lossy (``VP8``), lossless or extended.

    Args:
        data: The file's bytes, a RIFF ``WEBP`` container.

    Returns:
        Width and height; ``None`` for a header that is cut short or not one of the three.
    """
    if len(data) < _WEBP_HEADER:
        return None
    chunk = data[12:16]
    if chunk == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        width, height = data[26:28], data[28:30]
        return int.from_bytes(width, "little") & 0x3FFF, int.from_bytes(height, "little") & 0x3FFF
    if chunk == b"VP8L" and data[20] == _VP8L_SIGNATURE:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8X":
        width, height = data[24:27], data[27:30]
        return int.from_bytes(width, "little") + 1, int.from_bytes(height, "little") + 1
    return None


class _RefusedSvgError(Exception):
    """An SVG logo is refused while it is parsed: a DTD subset, an entity or too many elements."""


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- built while parsed
class _SvgElement:
    """One element of an SVG being cleaned: its name, attributes and content."""

    name: str
    """``<namespace URI> <local name>``, or the bare local name of an element in no namespace."""
    attributes: dict[str, str]
    """Its attributes, their names written the same way."""
    content: list[_SvgElement | str] = field(default_factory=list)
    """Its child elements and text, in document order."""


class _SvgReader:
    """Builds ``_SvgElement``s from expat's events; refuses DTD subsets, entities and bulk."""

    def __init__(self) -> None:
        """Start with no element read."""
        self.roots: list[_SvgElement] = []
        self.open: list[_SvgElement] = []
        self.count = 0

    def start(self, name: str, attributes: dict[str, str]) -> None:
        """Open an element inside the one open now.

        Args:
            name: Its name, the namespace URI and the local name joined by a space.
            attributes: Its attributes, named the same way.

        Raises:
            _RefusedSvgError: The document has more than ``MAX_LOGO_SVG_ELEMENTS`` elements.
        """
        self.count += 1
        if self.count > MAX_LOGO_SVG_ELEMENTS:
            raise _RefusedSvgError
        element = _SvgElement(name=name, attributes=dict(attributes))
        (self.open[-1].content if self.open else self.roots).append(element)
        self.open.append(element)

    def end(self, name: str) -> None:
        """Close the element open now.

        Args:
            name: Its name (expat checks it matches).
        """
        del name
        self.open.pop()

    def text(self, data: str) -> None:
        """Add text to the element open now.

        Args:
            data: The text, its references decoded.
        """
        if self.open:
            self.open[-1].content.append(data)

    def doctype(
        self, name: str, system_id: str | None, public_id: str | None, has_internal_subset: int
    ) -> None:
        """Accept a DOCTYPE that only names a DTD (never read); refuse one with a subset.

        Args:
            name: The document type's name.
            system_id: Its system identifier, if any.
            public_id: Its public identifier, if any.
            has_internal_subset: Whether it declares things itself (entities, attributes).

        Raises:
            _RefusedSvgError: It has an internal subset.
        """
        del name, system_id, public_id
        if has_internal_subset:
            raise _RefusedSvgError

    def refuse(self, *args: object) -> NoReturn:
        """Refuse an entity: declared, external, or referenced without a declaration.

        Args:
            args: What expat says about it.

        Raises:
            _RefusedSvgError: Always.
        """
        del args
        raise _RefusedSvgError


def _parse_svg(data: bytes) -> _SvgElement | None:
    """Parse an SVG's bytes, refusing every entity and any DTD subset before they are expanded.

    Expat reads the encoding the file declares (UTF-8 without one) and never reads an external
    DTD; comments and processing instructions (``xml-stylesheet``) are dropped.

    Args:
        data: The file's bytes.

    Returns:
        The root element; ``None`` for a document that is not well-formed, declares an entity or
        a DTD subset, references an entity XML does not predefine, or has more than
        ``MAX_LOGO_SVG_ELEMENTS`` elements.
    """
    reader = _SvgReader()
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.buffer_text = True
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.CharacterDataHandler = reader.text
    parser.StartDoctypeDeclHandler = reader.doctype
    parser.EntityDeclHandler = reader.refuse
    parser.ExternalEntityRefHandler = reader.refuse
    parser.SkippedEntityHandler = reader.refuse
    try:
        parser.ParseFile(BytesIO(data))
    except expat.ExpatError, _RefusedSvgError:
        return None
    return reader.roots[0] if reader.roots else None


def clean_svg(data: bytes) -> bytes | None:
    """Rewrite an SVG so that, whatever shows it, it runs nothing and loads nothing.

    Only elements of ``_SVG_ELEMENTS`` in the SVG namespace are kept; any other is dropped with
    its content (scripts, ``foreignObject``, images, animations, metadata, editors' elements). Of
    the attributes, event handlers (``on*``) and attributes in another namespace go, and so does
    any value ``_UNSAFE_CSS`` matches (``url()`` to another document, ``javascript:``, imports,
    escapes); ``href`` (also SVG 1.1's ``xlink:href``) stays only as a ``#fragment`` of the same
    document. A ``<style>`` whose CSS ``_UNSAFE_CSS`` matches is dropped. A ``<use>`` that copies
    another ``<use>``, or copies more than ``MAX_LOGO_SVG_ELEMENTS`` elements in all, refuses the
    file (copies of copies multiply a small file into a drawing no browser finishes). The result
    is written anew, UTF-8, with the SVG namespace as the default one.

    Args:
        data: The file's bytes.

    Returns:
        The cleaned document; ``None`` when the file is refused (see ``_parse_svg``), its root is
        not an SVG ``<svg>``, or the result is larger than ``MAX_LOGO_BYTES``.
    """
    root = _parse_svg(data)
    if root is None or root.name != f"{_SVG_NAMESPACE} svg":
        return None
    for element in _svg_elements(root):  # visits the kept children as they are filtered
        element.attributes = _safe_attributes(element.attributes)
        element.content = [c for c in element.content if isinstance(c, str) or _kept_element(c)]
    if not _uses_bounded(root):
        return None
    cleaned = _write_svg(root).encode()
    return cleaned if len(cleaned) <= MAX_LOGO_BYTES else None


def _svg_elements(root: _SvgElement) -> Iterator[_SvgElement]:
    """Walk an element and everything inside it, without recursion (any depth).

    An element's children are read after it was yielded, so the caller may filter them first.

    Args:
        root: Where to start.

    Yields:
        Each element, parents before their children.
    """
    pending = [root]
    while pending:
        element = pending.pop()
        yield element
        pending.extend(c for c in reversed(element.content) if isinstance(c, _SvgElement))


def _split_name(name: str) -> tuple[str, str]:
    """Split an expanded element or attribute name.

    Args:
        name: ``<namespace URI> <local name>`` or a bare local name.

    Returns:
        The namespace URI (empty for none) and the local name.
    """
    namespace, _, local = name.rpartition(" ")
    return namespace, local


def _kept_element(element: _SvgElement) -> bool:
    """Tell whether an SVG logo keeps an element (its content is looked at later).

    Args:
        element: The element.

    Returns:
        True for an element of ``_SVG_ELEMENTS`` in the SVG namespace, a ``<style>`` only when
        its CSS is safe.
    """
    namespace, local = _split_name(element.name)
    if namespace != _SVG_NAMESPACE or local not in _SVG_ELEMENTS:
        return False
    css = "".join(c for c in element.content if isinstance(c, str))
    return local != "style" or not _UNSAFE_CSS.search(css)


def _safe_attributes(attributes: Mapping[str, str]) -> dict[str, str]:
    """Keep the attributes of an SVG element that can neither run nor load anything.

    Args:
        attributes: The element's attributes, by expanded name.

    Returns:
        The kept ones; an ``xlink:href`` kept becomes a plain ``href``.
    """
    kept: dict[str, str] = {}
    for name, value in attributes.items():
        namespace, local = _split_name(name)
        if local == "href" and namespace in {"", _XLINK_NAMESPACE}:
            target = value.strip()
            if target.startswith("#") and not _UNSAFE_CSS.search(target):
                kept["href"] = target
        elif (
            namespace in {"", _XML_NAMESPACE}
            and not local.lower().startswith("on")
            and not _UNSAFE_CSS.search(value)
        ):
            kept[name] = value
    return kept


def _uses_bounded(root: _SvgElement) -> bool:
    """Tell whether the ``<use>`` elements of a cleaned SVG copy a bounded part of it.

    The work stops as soon as the bound is passed, so it is at most about twice the bound.

    Args:
        root: The cleaned document.

    Returns:
        False when a ``<use>`` copies another ``<use>`` (or itself), or the copies add up to more
        than ``MAX_LOGO_SVG_ELEMENTS`` elements.
    """
    use = f"{_SVG_NAMESPACE} use"
    by_id: dict[str, _SvgElement] = {}
    uses: list[_SvgElement] = []
    for element in _svg_elements(root):
        if key := element.attributes.get("id"):
            by_id.setdefault(key, element)
        if element.name == use:
            uses.append(element)
    copied = 0
    for element in uses:
        target = by_id.get(element.attributes.get("href", "").removeprefix("#"))
        for inside in _svg_elements(target) if target is not None else ():
            copied += 1
            if inside.name == use or copied > MAX_LOGO_SVG_ELEMENTS:
                return False
    return True


def _write_svg(root: _SvgElement) -> str:
    """Write a cleaned SVG back as text, without recursion; the SVG namespace is the default.

    Args:
        root: The cleaned document's root.

    Returns:
        The document.
    """
    parts: list[str] = []
    pending: list[_SvgElement | str] = [root]
    while pending:
        item = pending.pop()
        if isinstance(item, str):  # escaped text or a closing tag
            parts.append(item)
            continue
        local = _split_name(item.name)[1]
        written = [f' xmlns="{_SVG_NAMESPACE}"'] if item is root else []
        for name, value in item.attributes.items():
            namespace, attribute = _split_name(name)
            prefix = "xml:" if namespace == _XML_NAMESPACE else ""
            written.append(f' {prefix}{attribute}="{escape(value, quote=True)}"')
        parts.append(f"<{local}{''.join(written)}>")
        pending.append(f"</{local}>")
        pending.extend(
            escape(c, quote=False) if isinstance(c, str) else c for c in reversed(item.content)
        )
    return "".join(parts)


def instruction_candidates(paths: Sequence[str]) -> list[str]:
    """Name the instruction files to look for: the root's and the selected files' folders'.

    Folders go shallowest first (then by name), at most ``MAX_INSTRUCTION_DIRS`` of them, each
    with every name of ``INSTRUCTION_FILE_NAMES``; a folder named ``.git`` is never one.

    Args:
        paths: The selected files, repository-relative.

    Returns:
        The repository paths, in that order.
    """
    folders = {""}
    for path in paths:
        parts = path.split("/")[:-1]
        folders.update("/".join(parts[:depth]) for depth in range(1, len(parts) + 1))
    kept = sorted(
        (f for f in folders if ".git" not in f.lower().split("/")),
        key=lambda f: (f.count("/") + bool(f), f),
    )[:MAX_INSTRUCTION_DIRS]
    return [
        f"{folder}/{name}" if folder else name for folder in kept for name in INSTRUCTION_FILE_NAMES
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportedVersion:
    """Every article of one library version at one commit, chunked with ``config_hash``."""

    library: str
    """The library ID."""
    ref: str
    """The version's ref."""
    kind: RefKind
    """What the ref is."""
    commit_sha: str
    """The full SHA of the commit imported."""
    config_hash: str
    """The chunker's ``config_hash``: keys the chunk sets."""
    articles: tuple[ImportedArticle, ...]
    """Every article, chunked."""
    images: tuple[ImportedImage, ...] = ()
    """The images the articles reference, within the version's budget."""
    refresh: bool = False
    """The version must still exist when it is stored (a re-sync never re-creates a removed one)."""
    renamed_from: str | None = None
    """The ref whose commit ``renames`` were detected against, also when nothing moved (the
    version this one follows); ``None`` when no version was compared."""
    renames: tuple[GitRename, ...] = ()
    """Renames from ``renamed_from``'s commit to this one, Markdown files only."""
    origin: VersionOrigin = VersionOrigin.MANUAL
    """Given to the version when this creates it; a version that exists keeps its own."""
    instructions: tuple[ImportedInstruction, ...] = ()
    """The commit's instruction files, kept with the manifest (only with repo guidance on)."""


def git_blob_sha(data: bytes) -> str:
    """Return the SHA-1 git gives a file with exactly these bytes.

    Args:
        data: The file's bytes.

    Returns:
        The blob SHA, hexadecimal.
    """
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


@dataclass(frozen=True, slots=True, kw_only=True)
class Removed:
    """What the catalog took out: the manifests other domains must forget, the new default."""

    library: str
    """The library ID."""
    ref: str | None
    """The removed version; ``None`` when the whole library was removed."""
    manifest_ids: tuple[str, ...]
    """The deleted manifests."""
    default_ref: str | None
    """The library's default version now; ``None`` when none is left."""


type ArticleTags = Mapping[str, tuple[str, ...]]
"""Article path -> every tag the article carries now."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TaggedPath:
    """Manual tags the catalog stored for a path, and the manifests whose articles they touched."""

    library: str
    """The library ID."""
    path: str
    """The article's repository path."""
    tags: tuple[str, ...]
    """Its manual tags, normalized."""
    retagged: Mapping[str, ArticleTags]
    """Manifest ID -> its touched articles."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredArticleTags:
    """What a stored article's imported tags are derived from, and what they are now."""

    path: str
    """The article's repository path."""
    front_matter: Mapping[str, Any]
    """Its stored front matter."""
    tags: tuple[str, ...]
    """Imported: path rules and front matter (manual tags are kept apart)."""

    def retagged(self, rules: Sequence[TagRule]) -> ImportedTags:
        """Return the imported tags the article gets under ``rules`` (as an import would).

        Args:
            rules: The library's tag rules.

        Returns:
            The imported tags and their sources.
        """
        return imported_tags(self.path, front_matter_tags(self.front_matter)[0], rules)


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredArticle:
    """What an import stored for a file: an import of the same file takes it instead of parsing.

    Found by path, git blob SHA and ``PARSER_VERSION``: the title and the image links depend on
    the path, everything else on the bytes and the parser. Tags are not stored here: they are
    derived again (path rules are the library's settings, which may have changed).
    """

    path: str
    """The file's repository path."""
    blob_sha: str
    """The file's git blob SHA."""
    title: str
    """The title the parse gave."""
    front_matter: Mapping[str, Any]
    """The front matter the parse gave."""
    content: str
    """The body the parse gave."""

    def parsed(self) -> ParsedArticle | None:
        """Return what ``parse_article`` gives the file, rebuilt without parsing it.

        ``None`` when only a parse can tell whether the front matter was malformed (kept in the
        body, with a note to list again; ``stored_front_matter_problems``).

        Returns:
            The parsed article, or ``None``.
        """
        kept = stored_front_matter_problems(
            self.path, self.content, self.front_matter, self.blob_sha
        )
        if kept is None:
            return None
        front_matter = dict(self.front_matter)
        tags, problems = _declared(front_matter)
        return ParsedArticle(
            path=self.path,
            title=self.title,
            body=self.content,
            tags=tags,
            description=_description(front_matter),
            front_matter=front_matter,
            problems=(*kept, *problems),
            images=image_paths(self.path, self.content),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredTags:
    """The active manifest of a version, with the tag sources of its articles."""

    manifest_id: str
    """The active manifest."""
    articles: tuple[StoredArticleTags, ...]
    """Every article's tag sources."""


class SettingsChange(StrEnum):
    """What an edit of a library's settings asks of its versions; each does what follows it too.

    ``PATHS`` re-imports with the new chunking and tag rules, ``CHUNKING`` re-tags as well.
    """

    PATHS = "paths"
    """The selection changed: every version is fetched again at its commit and re-imported."""
    CHUNKING = "chunking"
    """The chunking changed: every version is re-chunked from what is stored, nothing fetched."""
    TAGS = "tags"
    """Only tag rules changed: every version is re-tagged from what is stored, nothing fetched."""

    @property
    def reach(self) -> int:
        """How much it redoes: a change of greater reach does all that one of smaller reach does."""
        return {SettingsChange.TAGS: 1, SettingsChange.CHUNKING: 2, SettingsChange.PATHS: 3}[self]


@dataclass(frozen=True, slots=True, kw_only=True)
class CopiedArticle:
    """An article of a version's copied manifest, with its stored text (re-chunking)."""

    path: str
    """The file's repository path."""
    blob_sha: str
    """The file's git blob SHA."""
    title: str
    """The stored title."""
    front_matter: Mapping[str, Any]
    """The stored front matter."""
    tags: tuple[str, ...]
    """Imported: path rules and front matter (manual tags are kept apart)."""
    content: str
    """The stored body."""

    def parsed(self) -> ParsedArticle | None:
        """Return the article as the parser gave it: what a chunker cuts.

        ``None`` when only a parse of the file can tell whether its front matter was malformed
        (``stored_front_matter_problems``): the version is then re-imported.

        Returns:
            The parsed article, or ``None``.
        """
        problems = stored_front_matter_problems(
            self.path, self.content, self.front_matter, self.blob_sha
        )
        if problems is None:
            return None
        return ParsedArticle(
            path=self.path,
            title=self.title,
            body=self.content,
            front_matter=dict(self.front_matter),
            problems=problems,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class CopiedVersion:
    """A version's active manifest copied into a new pending one, to be re-chunked."""

    manifest_id: str
    """The copy: pending, with the same entries, images and renames."""
    kind: RefKind
    """What the version's ref is."""
    commit_sha: str
    """The commit the version serves."""
    articles: tuple[CopiedArticle, ...]
    """Every article, with its stored text."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Collected:
    """What one collector deleted."""

    deleted: int
    """How many things it deleted."""


def compose_renames(
    earlier: Sequence[GitRename], latest: Sequence[GitRename], articles: Collection[str]
) -> tuple[GitRename, ...]:
    """Chain a branch's earlier renames with the ones of its latest sync.

    ``A -> B`` earlier and ``B -> C`` now gives ``A -> C`` (the lower similarity); renames of
    the latest sync stay too, unless their old path is one the earlier map already tells about.
    Entries whose target is not an article any more, or that came back to their old path, go.

    Args:
        earlier: The renames the branch had.
        latest: The renames of its latest sync.
        articles: The article paths of the new version.

    Returns:
        The chained renames, at most ``MAX_RENAMES``.
    """
    now = {r.old_path: r for r in latest}
    chained = [
        replace(
            r,
            new_path=(moved := now.get(r.new_path, r)).new_path,
            similarity=min(r.similarity, moved.similarity),
        )
        for r in earlier
    ]
    seen = {r.old_path for r in chained}
    chained += [r for r in latest if r.old_path not in seen]
    return tuple(r for r in chained if r.new_path in articles and r.new_path != r.old_path)[
        :MAX_RENAMES
    ]


# ---------------------------------------------------------------- the sources file (TEAM-02)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeclaredLibrary:
    """A library as a sources file declares it, normalized the way the server stores it.

    A setting left ``None`` is not managed: plan never compares it and apply never changes it.
    ``manages_auto_sync`` says whether the scheduled check is managed; then ``auto_sync`` is the
    wanted schedule, ``None`` meaning off.
    """

    library_id: str
    """The canonical (lower-case) library ID."""
    url: RepositoryUrl
    """The repository."""
    refs: tuple[str, ...]
    """The versions to have, in the file's order: the first one is imported when it is created."""
    include: tuple[str, ...] | None = None
    """The paths to import; ``None``: not managed."""
    exclude: tuple[str, ...] | None = None
    """The paths to leave out; ``None``: not managed."""
    tag_rules: tuple[TagRule, ...] | None = None
    """The tag rules; ``None``: not managed."""
    chunking: ChunkingConfig | None = None
    """The chunking; ``None``: not managed."""
    title: str | None = None
    """The library's title, kept like an edit by hand; ``None``: not managed."""
    description: str | None = None
    """The library's description, kept like an edit by hand; ``None``: not managed. Empty is a
    declared "no description"."""
    manages_auto_sync: bool = False
    """Whether the scheduled check is managed."""
    auto_sync: AutoSync | None = None
    """The wanted schedule when managed; ``None`` turns it off."""

    @property
    def manages_paths(self) -> bool:
        """Whether either path list is managed: then empty lists mean every file."""
        return self.include is not None or self.exclude is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class CurrentLibrary:
    """What the instance has for a library, as far as a sources file can declare it."""

    library_id: str
    """The canonical library ID."""
    source: ImportSource
    """Its repository and settings."""
    versions: tuple[ImportedRef, ...] = ()
    """Its versions."""
    busy_refs: frozenset[str] = frozenset()
    """Refs whose import is queued or running: present already for a sources file."""
    auto_sync: AutoSync | None = None
    """Its scheduled check; ``None``: off."""


class SourcesField(StrEnum):
    """A library setting a sources file manages."""

    INCLUDE_PATHS = "include_paths"
    EXCLUDE_PATHS = "exclude_paths"
    TAG_RULES = "tag_rules"
    CHUNKING = "chunking"
    TITLE = "title"
    DESCRIPTION = "description"

    @property
    def is_text(self) -> bool:
        """Whether this is the library's text, stored apart from its import settings."""
        return self in {SourcesField.TITLE, SourcesField.DESCRIPTION}


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryUpdate:
    """How an existing library differs from its declaration, and what apply does about it."""

    declared: DeclaredLibrary
    """The declaration."""
    current: CurrentLibrary
    """The library as it is."""
    changed: tuple[SourcesField, ...] = ()
    """The managed settings that differ (as sets: order and spelling do not count)."""
    refs_to_add: tuple[str, ...] = ()
    """Declared refs that are neither versions nor being imported."""
    auto_sync_changes: bool = False
    """The scheduled check is turned on, off or changed."""
    reprocess: SettingsChange | None = None
    """What the settings change asks of the versions; ``None``: no re-processing job."""
    undeclared_versions: tuple[str, ...] = ()
    """``manual`` versions the file does not declare (``auto`` ones belong to the schedule)."""
    prune: bool = False
    """Whether apply removes ``undeclared_versions``."""

    @property
    def library_id(self) -> str:
        """The library ID."""
        return self.current.library_id

    @property
    def selection(self) -> PathSelection:
        """The paths to store: the declared ones, the stored ones where the file has none."""
        stored = self.current.source.selection
        include, exclude = self.declared.include, self.declared.exclude
        return PathSelection(
            include=stored.include if include is None else include,
            exclude=stored.exclude if exclude is None else exclude,
        )

    @property
    def tag_rules(self) -> tuple[TagRule, ...]:
        """The tag rules to store: the declared ones, else the stored ones."""
        declared = self.declared.tag_rules
        return self.current.source.tag_rules if declared is None else declared

    @property
    def settings_changed(self) -> bool:
        """Whether an import setting (paths, tag rules, chunking) differs."""
        return any(not name.is_text for name in self.changed)

    @property
    def text_changed(self) -> bool:
        """Whether the title or the description differs."""
        return any(name.is_text for name in self.changed)

    @property
    def writes(self) -> bool:
        """Whether apply calls any write port for the library."""
        return bool(
            self.changed
            or self.refs_to_add
            or self.auto_sync_changes
            or (self.prune and self.undeclared_versions)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceError:
    """A declared library that plan cannot reconcile; apply leaves it alone."""

    library_id: str
    """The declared library ID."""
    code: str
    """A stable machine code, e.g. ``source_mismatch``."""
    message: str
    """What is wrong, for people."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SourcesPlan:
    """The difference between a sources file and the instance (``plan_sources``)."""

    create: tuple[DeclaredLibrary, ...] = ()
    """Declared libraries that do not exist."""
    update: tuple[LibraryUpdate, ...] = ()
    """Existing libraries that differ from their declaration (or have undeclared versions)."""
    unchanged: tuple[str, ...] = ()
    """Existing libraries that match their declaration."""
    undeclared: tuple[CurrentLibrary, ...] = ()
    """Libraries the file does not declare."""
    errors: tuple[SourceError, ...] = ()
    """Declared libraries that cannot be reconciled."""
    prune: bool = False
    """Whether apply removes undeclared libraries and versions."""


def _same_repository(declared: RepositoryUrl, stored: RepositoryUrl) -> bool:
    """Tell whether two URLs name one repository.

    A trailing ``/`` or ``.git`` (in any letter case) and the letter case of the scheme and
    host do not count. The path keeps its case: forges differ on whether it matters.

    Args:
        declared: The URL the file declares.
        stored: The URL the library was created from.

    Returns:
        True when they are the same repository.
    """
    return _repository_key(declared.url) == _repository_key(stored.url)


def _repository_key(url: str) -> str:
    """Spell a URL the way ``_same_repository`` compares it.

    Args:
        url: A URL that passed ``RepositoryUrl.parse``.

    Returns:
        The URL without a trailing ``/`` or ``.git``, its scheme and host in lower case.
    """
    url = url.rstrip("/")
    if url[-len(".git") :].lower() == ".git":
        url = url[: -len(".git")]
    if "://" in url:
        parts = urlsplit(url)
        user, at, host = parts.netloc.rpartition("@")
        return f"{parts.scheme.lower()}://{user}{at}{host.lower()}{parts.path}"
    if match := _SCP_LIKE.fullmatch(url):
        return f"{match['user']}@{match['host'].lower()}:{match['path']}"
    return url


def _schedule(auto_sync: AutoSync | None) -> tuple[object, ...] | None:
    """Return what a sources file can say about a schedule (not when it last ran).

    Args:
        auto_sync: A schedule, or ``None`` for off.

    Returns:
        Its settings, or ``None``.
    """
    if auto_sync is None:
        return None
    return (
        auto_sync.tag_pattern,
        auto_sync.keep_last,
        auto_sync.interval_minutes,
        auto_sync.sync_branches,
    )


def _changed_fields(declared: DeclaredLibrary, source: ImportSource) -> tuple[SourcesField, ...]:
    """List the managed settings that differ from the stored ones, compared as sets.

    Args:
        declared: The declaration.
        source: The stored settings.

    Returns:
        The fields that differ, in ``SourcesField`` order.
    """
    stored = source.selection
    pairs: tuple[tuple[SourcesField, object, object], ...] = (
        (SourcesField.INCLUDE_PATHS, declared.include, frozenset(stored.include)),
        (SourcesField.EXCLUDE_PATHS, declared.exclude, frozenset(stored.exclude)),
        (SourcesField.TAG_RULES, declared.tag_rules, frozenset(source.tag_rules)),
    )
    changed = [
        name for name, wanted, have in pairs if wanted is not None and frozenset(wanted) != have
    ]
    if declared.chunking is not None and declared.chunking != source.chunking:
        changed.append(SourcesField.CHUNKING)
    if declared.title is not None and declared.title != source.title:
        changed.append(SourcesField.TITLE)
    if declared.description is not None and declared.description != source.description:
        changed.append(SourcesField.DESCRIPTION)
    return tuple(changed)


def _reprocess_of(changed: Collection[SourcesField]) -> SettingsChange | None:
    """Say which re-processing a settings change queues (as ``UpdateLibrarySettings`` does).

    Args:
        changed: The settings that change.

    Returns:
        The widest change, or ``None``.
    """
    if {SourcesField.INCLUDE_PATHS, SourcesField.EXCLUDE_PATHS} & set(changed):
        return SettingsChange.PATHS
    if SourcesField.CHUNKING in changed:
        return SettingsChange.CHUNKING
    if SourcesField.TAG_RULES in changed:
        return SettingsChange.TAGS
    return None


def _update_of(declared: DeclaredLibrary, current: CurrentLibrary, *, prune: bool) -> LibraryUpdate:
    """Compare one declared library with what the instance has.

    Args:
        declared: The declaration.
        current: The library as it is.
        prune: Whether undeclared versions are removed.

    Returns:
        The difference (``writes`` false and no undeclared version: unchanged).
    """
    present = {v.ref for v in current.versions} | current.busy_refs
    changed = _changed_fields(declared, current.source)
    reprocess = _reprocess_of(changed)
    if not (current.versions or current.busy_refs):
        reprocess = None  # nothing to re-process: imports to come read the new settings
    wanted = set(declared.refs)
    return LibraryUpdate(
        declared=declared,
        current=current,
        changed=changed,
        refs_to_add=tuple(r for r in declared.refs if r not in present),
        auto_sync_changes=declared.manages_auto_sync
        and _schedule(declared.auto_sync) != _schedule(current.auto_sync),
        reprocess=reprocess,
        undeclared_versions=tuple(
            v.ref
            for v in current.versions
            if v.origin is VersionOrigin.MANUAL and v.ref not in wanted
        ),
        prune=prune,
    )


def plan_sources(
    declared: Sequence[DeclaredLibrary], current: Sequence[CurrentLibrary], *, prune: bool = False
) -> SourcesPlan:
    """Compare a sources file with the instance (pure; nothing is called).

    A declared library that does not exist is created; one that exists with the same repository
    is compared setting by setting, only for the settings it manages; one whose ID exists with
    another repository is a ``source_mismatch`` error. A declared ref is present when it is a
    version or its import is queued or running, so an apply right after another one is a no-op.
    ``manual`` versions the file does not declare and libraries it does not declare are always
    listed, and removed by apply only with ``prune``; ``auto`` versions are never listed.

    Args:
        declared: The libraries the file declares, IDs unique.
        current: Every library of the instance.
        prune: Whether apply removes what the file does not declare.

    Returns:
        The plan.
    """
    have = {c.library_id: c for c in current}
    create: list[DeclaredLibrary] = []
    update: list[LibraryUpdate] = []
    unchanged: list[str] = []
    errors: list[SourceError] = []
    for wanted in declared:
        found = have.get(wanted.library_id)
        if found is None:
            create.append(wanted)
        elif not _same_repository(wanted.url, found.source.url):
            message = (
                f"library {wanted.library_id!r} exists with another repository URL; "
                "declare that URL or another id"
            )
            errors.append(
                SourceError(library_id=wanted.library_id, code=SOURCE_MISMATCH, message=message)
            )
        elif (diff := _update_of(wanted, found, prune=prune)).writes or diff.undeclared_versions:
            update.append(diff)
        else:
            unchanged.append(found.library_id)
    named = {d.library_id for d in declared}
    return SourcesPlan(
        create=tuple(create),
        update=tuple(update),
        unchanged=tuple(unchanged),
        undeclared=tuple(c for c in current if c.library_id not in named),
        errors=tuple(errors),
        prune=prune,
    )
