"""Elements set apart from the text, as Markdown."""

from dataclasses import dataclass

from docutils import nodes

from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    escape,
    inline_first,
    prefixed,
    wrapped,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._blocks._render import (
    RenderAll,
    RenderOne,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._inline import InlineWriter
from exactdocs.ingestion.constants._restructuredtext import _ADMONITIONS


@dataclass(frozen=True, slots=True, kw_only=True)
class AsideWriter:
    """Writes quotes, admonitions, topics, figures and footnotes."""

    inline: InlineWriter
    """Writes inline content."""
    render: RenderAll
    """Writes the body elements inside one (``BlockWriter``)."""
    render_one: RenderOne
    """Writes one body element (``BlockWriter``)."""

    def quote(self, node: nodes.block_quote, level: int) -> list[str]:
        """Write a block quote (with its attribution).

        Args:
            node: The quote.
            level: The section depth.

        Returns:
            The block.
        """
        blocks = []
        for child in node.children:
            if isinstance(child, nodes.attribution):
                blocks.append(f"— {self.inline.write(child)}")
            else:
                blocks.extend(self.render_one(child, level))
        return [prefixed("\n\n".join(blocks), "> ", "> ")] if blocks else []

    def admonition(self, node: nodes.Element, level: int) -> list[str]:
        """Write an admonition as a GitHub alert, its title (if any) in bold first.

        Args:
            node: The admonition.
            level: The section depth.

        Returns:
            The block.
        """
        kind = node.tagname
        if kind == "admonition":
            named = [c for c in node.get("classes", []) if c in _ADMONITIONS]
            kind = named[0] if named else kind
        title = node.next_node(nodes.title)
        body = self.render([c for c in node.children if not isinstance(c, nodes.title)], level)
        if title is not None:
            body = inline_first(body, f"**{self.inline.write(title).strip()}**")
        alert = "\n".join([f"[!{_ADMONITIONS.get(kind, 'NOTE')}]", "\n\n".join(body)]).rstrip()
        return [prefixed(alert, "> ", "> ")]

    def topic(self, node: nodes.Element, level: int) -> list[str]:
        """Write a topic or sidebar: its title in bold, then its body.

        Args:
            node: The topic or sidebar.
            level: The section depth.

        Returns:
            The blocks.
        """
        if "contents" in node.get("classes", []):  # docutils' own table of contents
            return []
        title = node.next_node(nodes.title)
        heading = [f"**{self.inline.write(title).strip()}**"] if title is not None else []
        body = [c for c in node.children if not isinstance(c, nodes.title | nodes.subtitle)]
        return [*heading, *self.render(body, level)]

    def figure(self, node: nodes.figure, level: int) -> list[str]:
        """Write a figure: its image, caption (in italics) and legend.

        Args:
            node: The figure.
            level: The section depth.

        Returns:
            The blocks.
        """
        blocks: list[str] = []
        for child in node.children:
            if isinstance(child, nodes.caption):
                blocks.append(wrapped("*", self.inline.write(child)))
            else:
                blocks.extend(self.render_one(child, level))
        return blocks

    def note(self, node: nodes.Element, level: int) -> list[str]:
        """Write a footnote or citation as ``[label] text``.

        Args:
            node: The footnote or citation.
            level: The section depth.

        Returns:
            The blocks.
        """
        label = node.next_node(nodes.label)
        name = f"\\[{escape(label.astext() if label is not None else '')}\\]"
        body = self.render([c for c in node.children if not isinstance(c, nodes.label)], level)
        return [f"{name} {body[0]}", *body[1:]] if body else [name]
