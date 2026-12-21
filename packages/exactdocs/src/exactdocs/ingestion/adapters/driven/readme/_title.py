"""A README's title: its first H1, else the logo it opens with."""

from collections.abc import Iterator, Sequence

from markdown_it.token import Token

from exactdocs.ingestion.adapters.driven.readme._head import HeadEvent, HtmlHead
from exactdocs.ingestion.adapters.driven.readme._text import inline_text, is_badge, logo_name


def readme_title(tokens: Sequence[Token]) -> tuple[str | None, int]:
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
                if first_image and not text_seen and not is_badge(source):
                    name = logo_name(value)
                    logo = (name, index) if name else None
                first_image = False
            case _:
                text_seen = True
    return logo if logo is not None else (None, 0)


def _html_events(html: str) -> list[HeadEvent]:
    """Parse a piece of README HTML; an ``<h1>`` left open still counts.

    Args:
        html: An HTML block or inline tag.

    Returns:
        Its events, in order.
    """
    parser = HtmlHead()
    parser.feed(html)
    parser.close()
    parser.handle_endtag("h1")
    return parser.events


def _head_events(tokens: Sequence[Token]) -> Iterator[tuple[int, HeadEvent]]:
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
                text = inline_text(inline) or logo_name(_image_alt(inline))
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


def _inline_events(inline: Token) -> Iterator[HeadEvent]:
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
