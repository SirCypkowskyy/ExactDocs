"""How an included text takes the place of its directive, with its links still right."""

import posixpath
import re

from exactdocs.ingestion.adapters.driven.markup._repeats import Repeats
from exactdocs.ingestion.adapters.driven.markup.docfx._code import CodeSpans
from exactdocs.ingestion.constants._chunker import BLOCK_PREFIX, DOCFX_INCLUDE, LINK_TARGET
from exactdocs.ingestion.constants._models import _SCHEME


def placed(included: str, before: str, after: str) -> str:
    """Shape an included text for where its directive stands.

    Alone on its lines (maybe in a quote or a list item), the text comes as it is, every line after
    the first behind the same quote marks and indent. Inside a line, such as in a sentence or a
    table cell, it comes as one line.

    Args:
        included: The included text.
        before: What the directive's line holds before it.
        after: What the line holds after it.

    Returns:
        The text to put in the directive's place.
    """
    prefix = BLOCK_PREFIX.fullmatch(before)
    if prefix is None or after.strip():
        return " ".join(line.strip() for line in included.splitlines() if line.strip())
    quote = prefix["quote"]
    lead = quote + " " * (len(before.expandtabs(4)) - len(quote.expandtabs(4)))
    first, *rest = included.split("\n")
    # Only an empty line loses the spaces at its end: elsewhere two of them break the line.
    return "\n".join([first, *(lead + line if line.strip() else lead.rstrip() for line in rest)])


def rebased(text: str, source: str, target: str, repeats: Repeats) -> str:
    """Rewrite the relative links of a text for an article in another folder.

    Args:
        text: The Markdown text.
        source: The folder its links are relative to.
        target: The folder they will be read from.
        repeats: What the longer links may add to the article.

    Returns:
        The text; links in code, absolute ones, those that leave the repository, those past the
        budget and the paths of directives that were not expanded are kept.
    """
    if source == target or not LINK_TARGET.search(text):
        return text
    code = CodeSpans.of(text)
    directives = {match.start("target") for match in DOCFX_INCLUDE.finditer(text)}

    def moved(match: re.Match[str]) -> str:
        """Rewrite one link.

        Args:
            match: What stands before the target, and the target.

        Returns:
            Both, the target relative to the new folder.
        """
        if code.holds(match.start()) or match.start("target") in directives:
            return match[0]
        link = _moved(match["target"], source, target)
        if not repeats.spend(len(link) - len(match["target"]), "links of included files"):
            return match[0]
        return match["before"] + link

    return LINK_TARGET.sub(moved, text)


def _moved(link: str, source: str, target: str) -> str:
    """Rewrite one link target.

    Args:
        link: The target as written.
        source: The folder it is relative to.
        target: The folder it will be read from.

    Returns:
        The target for the new folder, or as written when it is not a relative path.
    """
    path = re.split(r"[?#]", link, maxsplit=1)[0]
    if not path or path.startswith(("/", "~")) or _SCHEME.match(link):
        return link
    absolute = posixpath.normpath(posixpath.join(source, path))
    if absolute == ".." or absolute.startswith("../"):
        return link
    slash = "/" if path.endswith("/") else ""
    return posixpath.relpath(f"/{absolute}", f"/{target}") + slash + link[len(path) :]
