"""The logo images at the top of a README."""

from collections.abc import Sequence

from markdown_it.token import Token

from exactdocs.ingestion.adapters.driven.readme._images import HtmlImages
from exactdocs.ingestion.adapters.driven.readme._text import is_badge
from exactdocs.ingestion.constants import MAX_README_LOGOS
from exactdocs.ingestion.constants._models import _LOGO_NAME, _MAX_LOGO_SOURCE, _README_LOGO_TOKENS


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
                and not is_badge(source)
                and (_LOGO_NAME.search(source) or _LOGO_NAME.search(alt))
            ):
                found[source] = None
    return tuple(found)[:MAX_README_LOGOS]


def _html_images(html: str) -> list[tuple[str, str]]:
    """List the images of a piece of README HTML.

    Args:
        html: An HTML block or inline tag.

    Returns:
        ``(alt, src)`` of each ``<img>``, in order.
    """
    parser = HtmlImages()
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
