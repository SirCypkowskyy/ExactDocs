"""Pure ingestion logic: git URL parsing and article parsing (front matter, title, invisibles).

Parsing covers front matter, the title rule and removal of invisible characters. Nothing here
touches the filesystem or evaluates content. ``.mdx`` is plain Markdown: JSX, ``import`` and
``export`` lines stay in the body as text and are never executed.

The models not cut into topic modules yet, behind the package's re-exports (#886 cuts them).
"""

from collections.abc import Iterator, Sequence
from html.parser import HTMLParser

from markdown_it import MarkdownIt
from markdown_it.token import Token

from exactdocs.ingestion.constants import (
    MAX_README_LOGOS,
    README_DESCRIPTION_MAX,
    README_TITLE_MAX,
)
from exactdocs.ingestion.constants._models import (
    _BADGE_SOURCES,
    _LOGO_NAME,
    _LOGO_WORDS,
    _MAX_LOGO_SOURCE,
    _README_LABEL,
    _README_LOGO_TOKENS,
    _README_NAV_CHARS,
)
from exactdocs.ingestion.models._articles._parsing._article import parse_article
from exactdocs.ingestion.models._articles._readme import ReadmeSummary

_readme_markdown = MarkdownIt("commonmark").enable("table")  # a table is not a description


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
