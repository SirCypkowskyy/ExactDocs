"""Block styles: a code block's language, admonitions, quotes and verses."""

from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._pending import Pending
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._render import Render
from exactdocs.ingestion.adapters.driven.markup.asciidoc._inline import InlineWriter
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import inline_first, prefixed
from exactdocs.ingestion.constants._asciidoc import _ADMONITIONS, _LANGUAGE_TOKEN, _Admonition


def code_language(pending: Pending, default: str) -> str:
    """The language of a code block: ``[source,java]``, ``language=``, ``:source-language:``.

    Args:
        pending: The block's attributes.
        default: The article's ``:source-language:``.

    Returns:
        The language ('' for none).
    """
    style = pending.style.lower()
    language = pending.named.get("language", "")
    if not language and style in {"source", ""} and len(pending.positional) > 1:
        language = pending.positional[1]
    if not language and style == "source":
        language = default
    language = language.strip().lower()
    return language if _LANGUAGE_TOKEN.match(language) else ""


def alert(kind: _Admonition, body: list[str], pending: Pending, inline: InlineWriter) -> list[str]:
    """Write an admonition as a GitHub alert, its title (if any) in bold first.

    Args:
        kind: ``NOTE``, ``TIP``, ``IMPORTANT``, ``WARNING`` or ``CAUTION``.
        body: Its blocks, as Markdown.
        pending: Its attributes (title).
        inline: Writes the title.

    Returns:
        The block.
    """
    if pending.title:
        body = inline_first(body, f"**{inline.write(pending.title)}**")
    written = "\n".join([f"[!{_ADMONITIONS[kind]}]", "\n\n".join(body)]).rstrip()
    return [prefixed(written, "> ", "> ")]


def quote(
    inner: list[str], pending: Pending, depth: int, inline: InlineWriter, render: Render
) -> list[str]:
    """Write a quote or verse block as a Markdown quote, with its attribution.

    Args:
        inner: Its lines.
        pending: Its attributes (``[quote, author, source]``).
        depth: How deep in delimited blocks and lists this is.
        inline: Writes a verse's lines and the attribution.
        render: Writes a quote's content as blocks.

    Returns:
        The block.
    """
    if pending.style.lower() == "verse":
        text = "\\\n".join(inline.write(x) for x in inner if x.strip())
        body = [text] if text else []
    else:
        body = render(inner, depth + 1)
    cited = ", ".join(inline.write(p) for p in pending.positional[1:3] if p)
    if cited:
        body.append(f"— {cited}")
    return [prefixed("\n\n".join(body), "> ", "> ")] if body else []
