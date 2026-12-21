"""The text rules a README's title and logos share: visible text, logo names and badges."""

from markdown_it.token import Token

from exactdocs.ingestion.constants._models import (
    _BADGE_SOURCES,
    _LOGO_WORDS,
    _README_LABEL,
    _README_NAV_CHARS,
)


def logo_name(alt: str) -> str:
    """The project name an image's ``alt`` gives: without "logo" or "banner", collapsed.

    Args:
        alt: The image's ``alt`` text.

    Returns:
        The name; empty when nothing is left.
    """
    return " ".join(_LOGO_WORDS.sub(" ", alt).split()).strip(" -|:")


def is_badge(source: str) -> bool:
    """Tell a badge image (CI status, package version) by its source.

    Args:
        source: The image's ``src``.

    Returns:
        True for a badge.
    """
    lowered = source.lower()
    return any(part in lowered for part in _BADGE_SOURCES)


def inline_text(inline: Token, *, skip_link_only: bool = False) -> str:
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
