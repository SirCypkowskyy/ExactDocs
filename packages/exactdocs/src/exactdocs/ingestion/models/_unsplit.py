"""Pure ingestion logic: git URL parsing and article parsing (front matter, title, invisibles).

Parsing covers front matter, the title rule and removal of invisible characters. Nothing here
touches the filesystem or evaluates content. ``.mdx`` is plain Markdown: JSX, ``import`` and
``export`` lines stay in the body as text and are never executed.

The models not cut into topic modules yet, behind the package's re-exports (#886 cuts them).
"""

import hashlib
import math
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from html.parser import HTMLParser
from itertools import pairwise
from pathlib import PurePosixPath
from typing import Any

import yaml
from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.token import Token

from exactdocs.ingestion.constants import (
    CONVERTED_SUFFIXES,
    INSTRUCTION_FILE_NAMES,
    MAX_IMAGES_PER_ARTICLE,
    MAX_INSTRUCTION_DIRS,
    MAX_MARKUP_REASON,
    MAX_README_LOGOS,
    MAX_RENAMES,
    README_DESCRIPTION_MAX,
    README_TITLE_MAX,
    RESTRUCTUREDTEXT_SUFFIXES,
)
from exactdocs.ingestion.constants._chunker import _ADMONITION_MARKER, _CODE_INDENT
from exactdocs.ingestion.constants._models import (
    _ALWAYS_INVISIBLE,
    _BADGE_SOURCES,
    _FRONT_MATTER,
    _LOGO_NAME,
    _LOGO_WORDS,
    _MARKDOWN_INCLUDE,
    _MAX_LOGO_SOURCE,
    _MAX_RAW_TAGS,
    _NO_ALIASES,
    _README_LABEL,
    _README_LOGO_TOKENS,
    _README_NAV_CHARS,
    _STRAY_JOINER,
)
from exactdocs.ingestion.kinds import RefKind, VersionOrigin
from exactdocs.ingestion.models._articles._images import ImportedImage
from exactdocs.ingestion.models._articles._imported import ImportedArticle
from exactdocs.ingestion.models._articles._instructions import (
    ImportedInstruction,
)
from exactdocs.ingestion.models._articles._parsing._images import resolve_src
from exactdocs.ingestion.models._articles._readme import ReadmeSummary
from exactdocs.ingestion.models._articles._renames import GitRename
from exactdocs.ingestion.models._articles._tags import (
    ImportedTags,
    TagRule,
    imported_tags,
)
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


commonmark = MarkdownIt("commonmark")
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


def checked_tags(front_matter: Mapping[str, Any]) -> tuple[tuple[str, ...], list[str]]:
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


def front_matter_description(front_matter: Mapping[str, Any]) -> str | None:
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
    for token in commonmark.parse(body):
        for child in token.children or ():
            if child.type != "image" or len(found) >= MAX_IMAGES_PER_ARTICLE:
                continue
            if path := resolve_src(article_path, str(child.attrGet("src") or "").strip()):
                found[path] = None
    return tuple(found)


def load_front_matter(text: str) -> object:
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


def front_matter_reason(error: Exception) -> str:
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
        title=article_title(None, body, path),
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


# ---------------------------------------------------------------- project logos (#504)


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
        tags, problems = checked_tags(front_matter)
        return ParsedArticle(
            path=self.path,
            title=self.title,
            body=self.content,
            tags=tags,
            description=front_matter_description(front_matter),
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
