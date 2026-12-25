"""Body elements as Markdown blocks."""

from collections.abc import Callable, Sequence
from typing import Any

from docutils import nodes

from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    escape,
    fence,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._blocks._asides import AsideWriter
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._blocks._lists import ListWriter
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._blocks._messages import (
    MessageWriter,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._blocks._tables import TableWriter
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._code import code_language
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._context import Context
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._inline import InlineWriter
from exactdocs.ingestion.constants._markup import _PARAGRAPH_START, _TRANSITION
from exactdocs.ingestion.constants._restructuredtext import (
    _DOCTEST_LANGUAGE,
    _HIGHLIGHT_ATTRIBUTE,
    _MATH_LANGUAGE,
    _MAX_HEADING_LEVEL,
    _NBSP,
)


class BlockWriter:
    """Write a docutils document as Markdown: ``_blocks`` body elements, ``InlineWriter`` text."""

    def __init__(self, context: Context, document: nodes.document) -> None:
        """Prepare the writer and the ones it hands elements to.

        Args:
            context: The conversion's context.
            document: The parsed document.
        """
        self._document = document
        self._highlight = context.highlight
        self._inline = InlineWriter(context, document)
        lists = ListWriter(inline=self._inline, render=self._all)
        tables = TableWriter(inline=self._inline)
        asides = AsideWriter(inline=self._inline, render=self._all, render_one=self._blocks)
        messages = MessageWriter(context=context, render=self._all)
        self._block_writers: dict[type, Callable[[Any, int], list[str]]] = {
            nodes.section: self._section,
            nodes.literal_block: self._code,
            nodes.doctest_block: self._code,
            nodes.math_block: self._code,
            nodes.bullet_list: lists.items,
            nodes.enumerated_list: lists.items,
            nodes.definition_list: lists.definitions,
            nodes.field_list: lists.fields,
            nodes.option_list: lists.options,
            nodes.block_quote: asides.quote,
            nodes.line_block: self._line_block,
            nodes.table: tables.write,
            nodes.Admonition: asides.admonition,
            nodes.topic: asides.topic,
            nodes.sidebar: asides.topic,
            nodes.rubric: self._rubric,
            nodes.transition: self._rubric,
            nodes.image: self._image_block,
            nodes.figure: asides.figure,
            nodes.footnote: asides.note,
            nodes.citation: asides.note,
            nodes.system_message: messages.write,
            nodes.comment: self._comment,
            nodes.target: self._none,
            nodes.substitution_definition: self._none,
            nodes.pending: self._none,
            nodes.raw: self._none,
            nodes.title: self._none,
            nodes.meta: self._none,
            nodes.TextElement: self._text_block,
            nodes.Element: self._container,
        }

    def write(self) -> str:
        """Write the whole document.

        Returns:
            The Markdown body, ending with a newline ('' for an empty one).
        """
        children = list(self._document.children)
        first = next((c for c in children if not isinstance(c, nodes.comment | nodes.target)), None)
        if isinstance(first, nodes.field_list):  # Sphinx's file-wide metadata (:orphan:...)
            children.remove(first)
        text = "\n\n".join(self._all(children, 0)).strip("\n")
        return text + "\n" if text else ""

    def _all(self, children: Sequence[nodes.Node], level: int) -> list[str]:
        """Write body elements in order.

        Args:
            children: The elements.
            level: The section depth they are at.

        Returns:
            Their blocks.
        """
        return [block for child in children for block in self._blocks(child, level)]

    def _blocks(self, node: nodes.Node, level: int) -> list[str]:
        """Write one body element with the writer its class (or nearest base) has.

        Args:
            node: The element.
            level: The section depth it is at.

        Returns:
            Its blocks (none for what is not shown).
        """
        for kind in type(node).__mro__:
            if (write := self._block_writers.get(kind)) is not None:
                return write(node, level)
        return [escape(node.astext())] if node.astext().strip() else []

    def _none(self, node: nodes.Node, level: int) -> list[str]:
        """Write nothing: a target, a substitution definition, a title met on its own...

        Args:
            node: The element.
            level: The section depth.

        Returns:
            Nothing.
        """
        del node, level
        return []

    def _comment(self, node: nodes.comment, level: int) -> list[str]:
        """Write nothing; a ``highlight`` directive's marker sets the language of ``::`` blocks.

        Args:
            node: The comment.
            level: The section depth.

        Returns:
            Nothing.
        """
        del level
        if _HIGHLIGHT_ATTRIBUTE in node.attributes:
            self._highlight = node[_HIGHLIGHT_ATTRIBUTE]
        return []

    def _container(self, node: nodes.Element, level: int) -> list[str]:
        """Write an element's children (a container, compound, legend, description...).

        Args:
            node: The element.
            level: The section depth.

        Returns:
            The children's blocks.
        """
        return self._all(node.children, level)

    def _text_block(self, node: nodes.Element, level: int) -> list[str]:
        """Write a paragraph (or another text element); a start Markdown would misread is escaped.

        Args:
            node: The element.
            level: The section depth.

        Returns:
            The block.
        """
        del level
        text = self._inline.write(node).strip()
        return [f"\\{text}" if _PARAGRAPH_START.match(text) else text] if text else []

    def _section(self, node: nodes.section, level: int) -> list[str]:
        """Write a section: its heading, at its depth, then its body.

        Args:
            node: The section.
            level: The depth of the section around it.

        Returns:
            The blocks.
        """
        title = node.next_node(nodes.title)
        heading = self._inline.write(title).strip() if title is not None else ""
        hashes = "#" * min(level + 1, _MAX_HEADING_LEVEL)
        body = [c for c in node.children if not isinstance(c, nodes.title)]
        return [f"{hashes} {heading}".rstrip(), *self._all(body, level + 1)]

    def _code(self, node: nodes.Element, level: int) -> list[str]:
        """Write a code block in its language (the ``highlight`` one for a ``::`` block).

        Args:
            node: The block (a literal, doctest or math block).
            level: The section depth.

        Returns:
            The fenced block.
        """
        del level
        if isinstance(node, nodes.doctest_block):
            return [fence(node.astext(), _DOCTEST_LANGUAGE)]
        if isinstance(node, nodes.math_block):
            return [fence(node.astext(), _MATH_LANGUAGE)]
        language = node.get("language")
        if language is None:
            classes = [c for c in node.get("classes", []) if c != "code"]
            language = code_language(classes[0]) if classes else self._highlight
        return [fence(node.astext(), language)]

    def _line_block(self, node: nodes.line_block, level: int) -> list[str]:
        """Write a line block: each line kept, with a hard break; nested ones indented.

        Args:
            node: The line block.
            level: The section depth.

        Returns:
            The block.
        """
        del level
        lines = self._lines(node, 0)
        return ["\\\n".join(lines)] if lines else []

    def _lines(self, node: nodes.line_block, indent: int) -> list[str]:
        """The lines of a line block, nested blocks indented with no-break spaces.

        Args:
            node: The line block.
            indent: How deep it is nested in another line block.

        Returns:
            The lines, as Markdown.
        """
        lines: list[str] = []
        for child in node.children:
            if isinstance(child, nodes.line_block):
                lines.extend(self._lines(child, indent + 1))
            elif text := self._inline.write(child).strip():
                lines.append(_NBSP * (2 * indent) + text)
        return lines

    def _rubric(self, node: nodes.Element, level: int) -> list[str]:
        """Write a rubric in bold, or a transition as a rule.

        Args:
            node: The rubric or transition.
            level: The section depth.

        Returns:
            The block.
        """
        del level
        if isinstance(node, nodes.transition):
            return [_TRANSITION]
        return [f"**{self._inline.write(node).strip()}**"]

    def _image_block(self, node: nodes.image, level: int) -> list[str]:
        """Write an image on its own.

        Args:
            node: The image.
            level: The section depth.

        Returns:
            The block.
        """
        del level
        return [self._inline.image(node)]
