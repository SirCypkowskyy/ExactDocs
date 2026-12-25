"""DocBook cross references written as Markdown links."""

from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import escape
from exactdocs.ingestion.constants._markup import _MAX_EXPANDED


def cross_reference(target: str, endterm: str, text: str, context: Context) -> str:
    """Write a cross reference: a link to its target's section, in this file or another one.

    It shows its own words, else the ``endterm`` element's, else its target's title. The titles
    and links cross references repeat are charged to the context's budget; past it a reference
    shows its own words, or its target's ``id``, without a link, as one to an unknown ``id`` does.

    Args:
        target: The target's ``id``.
        endterm: The ``id`` of the element whose words it shows, if any.
        text: The reference's own words, as Markdown.
        context: The conversion's context.

    Returns:
        The Markdown.
    """
    title, anchor = context.anchors.get(target, ("", ""))
    link = f"#{anchor}" if anchor else ""
    words = "" if text else context.lookup.words(endterm)
    taken = bool(words)
    if not link:
        title, link = context.lookup.reference(target)
        taken = taken or bool(title or link)
        if not taken and context.lookup.index.targets.full:
            context.notes.append("not every id of the version is indexed")
    title = words or title
    cost = len(link.removeprefix("#")) + (0 if text else len(title))
    if cost > context.budget:
        context.notes.append(f"cross references past {_MAX_EXPANDED} characters are not linked")
        return text or escape(target)
    context.budget -= cost
    shown = text or escape(title or target)
    written = f"[{shown}]({link})" if link else shown
    if taken:
        context.lookup.used.setdefault(f"reference {written}")
    return written
