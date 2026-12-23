"""AsciiDoc blocks as Markdown: headings, paragraphs, delimited blocks and block macros."""

import re

from exactdocs.ingestion.adapters.driven.markup.asciidoc._attributes import attribute_list
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._lines import (
    closes,
    interrupts,
    is_term,
)
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._lists import write_list
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._pending import Pending
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._styles import (
    alert,
    code_language,
    quote,
)
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._tables import TableWriter
from exactdocs.ingestion.adapters.driven.markup.asciidoc._context import Context
from exactdocs.ingestion.adapters.driven.markup.asciidoc._inline import InlineWriter
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    dedented,
    escape,
    fence,
    link_target,
    shown_text,
    slug,
)
from exactdocs.ingestion.constants._asciidoc import (
    _ADMONITION_PARAGRAPH,
    _ADMONITIONS,
    _BLOCK_ANCHOR,
    _BLOCK_ATTRIBUTES,
    _BLOCK_MACRO,
    _BLOCK_TITLE,
    _BREAK,
    _CALLOUT_ITEM,
    _DELIMITER,
    _HEADING,
    _ID_DROP,
    _LIST_ITEM,
    _MARK,
    _MAX_HEADING_LEVEL,
    _MAX_NESTING,
    _TABLE,
    _XREF_MARK,
)
from exactdocs.ingestion.constants._markup import _TRANSITION


class BlockWriter:
    """Writes the preprocessed lines as Markdown blocks (package docs)."""

    def __init__(self, context: Context) -> None:
        """Start writing an article.

        Args:
            context: The conversion's context.
        """
        self._context = context
        self._inline = InlineWriter(context)
        self._tables = TableWriter(context=context, inline=self._inline, render=self._blocks)
        self._used: dict[str, int] = {}
        self._language = ""
        self._first = True

    def write(self, lines: list[str]) -> str:
        """Write the article.

        Args:
            lines: The preprocessed lines.

        Returns:
            The Markdown body.
        """
        body = "\n\n".join(b for b in self._blocks(lines, 0) if b.strip())
        return _XREF_MARK.sub(lambda m: self._inline.reference(int(m[1])), body) + "\n"

    def _blocks(self, lines: list[str], depth: int) -> list[str]:
        """Write a sequence of blocks.

        Args:
            lines: The lines.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The blocks, as Markdown.
        """
        if depth > _MAX_NESTING:
            self._context.notes.append(f"blocks nested more than {_MAX_NESTING} deep, kept as text")
            return [fence("\n".join(lines), "asciidoc")]
        blocks: list[str] = []
        pending = Pending()
        i = 0
        while i < len(lines):
            line = lines[i].rstrip()
            if line.startswith(_MARK):
                self._mark(line)
                i += 1
                continue
            if not line.strip():
                i += 1
                continue
            if (found := _BLOCK_ANCHOR.match(line)) is not None:
                pending.anchor = found[1]
                i += 1
                continue
            if _BLOCK_ATTRIBUTES.match(line) and not _DELIMITER.match(line):
                positional, named = attribute_list(line[1:-1])
                pending.positional, pending.named = positional or pending.positional, named
                pending.anchor = named.get("id", pending.anchor)
                i += 1
                continue
            if (found := _BLOCK_TITLE.match(line)) is not None and not line.startswith(".."):
                pending.title = found[1]
                i += 1
                continue
            written, i = self._block(lines, i, pending, depth)
            blocks.extend(written)
            self._first = False
            pending = Pending()
        return blocks

    def _block(
        self, lines: list[str], i: int, pending: Pending, depth: int
    ) -> tuple[list[str], int]:
        """Write the block that starts at line ``i``.

        Args:
            lines: The lines.
            i: Where the block starts.
            pending: What the lines before it said about it.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The block's Markdown and the line after it.
        """
        line = lines[i].rstrip()
        if (heading := _HEADING.match(line)) is not None:
            return self._heading(lines, i, heading, pending)
        if _BREAK.match(line):
            return ([] if line.startswith("<") else [_TRANSITION]), i + 1
        if (macro := _BLOCK_MACRO.match(line)) is not None:
            return self._macro(macro, pending), i + 1
        if _DELIMITER.match(line):
            end = next((j for j in range(i + 1, len(lines)) if closes(lines[j], line)), None)
            inner = lines[i + 1 : end]
            info = line[3:].strip() if line.startswith("```") else ""
            return self._delimited(line, info, inner, pending, depth), len(
                lines
            ) if end is None else end + 1
        if _LIST_ITEM.match(line) or _CALLOUT_ITEM.match(line) or is_term(line):
            return write_list(lines, i, depth, self._inline, self._blocks)
        end = i + 1
        while end < len(lines) and lines[end].strip() and not interrupts(lines[end]):
            end += 1
        paragraph = lines[i:end]
        return self._paragraph(paragraph, pending, depth), end

    def _mark(self, line: str) -> None:
        """Take an attribute the preprocessor handed on.

        Args:
            line: The marked line (``name=value``).
        """
        name, _, value = line[len(_MARK) :].partition("=")
        if name == "imagesdir":
            self._inline.imagesdir = value
        elif name == "source-language":
            self._language = value

    def _heading(
        self, lines: list[str], i: int, heading: re.Match[str], pending: Pending
    ) -> tuple[list[str], int]:
        """Write a section title as a heading; after the document title, skip the header.

        Args:
            lines: The lines.
            i: Where the title is.
            heading: Its ``_HEADING`` match.
            pending: What the lines before it said (its ID).

        Returns:
            The heading and the line after it (and after the header's author and revision).
        """
        level = len(heading[1])
        text = self._inline.write(heading[2])
        plain = shown_text(text)
        anchor = slug(plain, self._used)
        ids = {pending.anchor or "", "_" + _ID_DROP.sub("_", plain.lower()).strip("_")}
        self._inline.section(ids - {""}, anchor, plain)
        end = i + 1
        if level == 1 and self._first:  # the author and revision lines of the header
            while end < len(lines) and end < i + 3 and lines[end].strip():
                if lines[end].startswith(_MARK):
                    self._mark(lines[end])
                end += 1
        return [f"{'#' * min(level, _MAX_HEADING_LEVEL)} {text}".rstrip()], end

    def _macro(self, macro: re.Match[str], pending: Pending) -> list[str]:
        """Write a block macro: an image, a link to a video or audio file; a ``toc`` is dropped.

        Args:
            macro: The ``_BLOCK_MACRO`` match.
            pending: What the lines before it said (its title).

        Returns:
            The blocks.
        """
        kind, target, attributes = macro[1], macro[2], macro[3]
        caption = [f"**{self._inline.write(pending.title)}**"] if pending.title else []
        if kind == "toc":
            return []
        if kind == "image":
            return [*caption, self._inline.image(target, attributes)]
        link = self._context.substitute(target)
        return [*caption, f"[{escape(link)}]({link_target(link)})"]

    def _delimited(
        self, line: str, info: str, inner: list[str], pending: Pending, depth: int
    ) -> list[str]:
        """Write a delimited block by its kind and style.

        Args:
            line: The opening delimiter.
            info: A fenced block's info string.
            inner: The lines between the delimiters.
            pending: What the lines before it said.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The blocks.
        """
        style = pending.style.lower()
        title = [f"**{self._inline.write(pending.title)}**"] if pending.title else []
        kind = line[0]
        code = "\n".join(inner)
        if line.startswith("```") or (kind in {"-", "."} and line != "--"):
            blocks = [fence(code, info or code_language(pending, self._language))]
        elif kind == "+":
            math = style in {"stem", "latexmath", "asciimath"}
            blocks = [fence(code, "math" if math else "html")]
        elif _TABLE.match(line) and kind in {"|", "!", ",", ":"}:  # the only ones it matches
            blocks = self._tables.write(kind, inner, pending, depth)
        elif line == "--" and style in {"source", "listing", "literal"}:
            blocks = [fence(code, code_language(pending, self._language))]
        elif (label := style.upper()) in _ADMONITIONS:
            return alert(label, self._blocks(inner, depth + 1), pending, self._inline)
        elif kind == "_" or (style in {"quote", "verse"} and line == "--"):
            blocks = quote(inner, pending, depth, self._inline, self._blocks)
        else:  # example, sidebar, open block; comments say nothing
            commented = kind == "/" or style == "comment"
            blocks = [] if commented else self._blocks(inner, depth + 1)
        return [*title, *blocks] if blocks else []

    def _paragraph(self, lines: list[str], pending: Pending, depth: int) -> list[str]:
        """Write a paragraph by its style: text, an admonition, code, a quote.

        Args:
            lines: Its lines.
            pending: What the lines before it said.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The blocks.
        """
        title = [f"**{self._inline.write(pending.title)}**"] if pending.title else []
        style = pending.style.lower()
        indented = lines[0][:1] in {" ", "\t"}
        admonition = _ADMONITION_PARAGRAPH.match(lines[0])
        if (indented and style != "normal") or style in {"source", "listing", "literal", "pass"}:
            code = dedented(lines) if indented else lines
            language = "html" if style == "pass" else code_language(pending, self._language)
            blocks = [fence("\n".join(code), language)]
        elif (label := admonition[1] if admonition else style.upper()) in _ADMONITIONS:
            text = [admonition[2], *lines[1:]] if admonition else lines
            return alert(label, [self._inline.text(text)], pending, self._inline)
        elif style in {"quote", "verse"}:
            blocks = quote(lines, pending, depth, self._inline, self._blocks)
        else:
            blocks = [] if style == "comment" else [self._inline.text(lines)]
        return [*title, *blocks] if blocks else []
