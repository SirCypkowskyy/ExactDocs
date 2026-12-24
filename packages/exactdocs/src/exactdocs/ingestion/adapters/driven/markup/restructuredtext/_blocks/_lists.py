"""Lists as Markdown."""

from dataclasses import dataclass

from docutils import nodes

from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    code_span,
    inline_first,
    joined,
    prefixed,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._blocks._render import RenderAll
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._inline import InlineWriter


@dataclass(frozen=True, slots=True, kw_only=True)
class ListWriter:
    """Writes bullet, numbered, definition, field and option lists."""

    inline: InlineWriter
    """Writes inline content."""
    render: RenderAll
    """Writes the body elements inside one (``BlockWriter``)."""

    def items(self, node: nodes.Element, level: int) -> list[str]:
        """Write a bullet or numbered list; tight when every item is one line.

        Args:
            node: The list.
            level: The section depth.

        Returns:
            The block.
        """
        start = int(node.get("start", 1)) if isinstance(node, nodes.enumerated_list) else None
        items = []
        for n, item in enumerate(node.children):
            marker = "- " if start is None else f"{start + n}. "
            text = "\n\n".join(self.render(item.children, level))
            items.append(prefixed(text, marker, " " * len(marker)))
        return [joined(items)] if items else []

    def definitions(self, node: nodes.definition_list, level: int) -> list[str]:
        """Write a definition list as a list of ``**term**: definition`` items.

        Args:
            node: The list.
            level: The section depth.

        Returns:
            The block.
        """
        items = []
        for item in node.children:
            term = "".join(
                self.inline.write(c) if isinstance(c, nodes.term) else f" : {self.inline.write(c)}"
                for c in item.children
                if isinstance(c, nodes.term | nodes.classifier)
            )
            definition = item.next_node(nodes.definition)
            blocks = self.render(definition.children, level) if definition is not None else []
            items.append(prefixed("\n\n".join(inline_first(blocks, f"**{term}**")), "- ", "  "))
        return [joined(items)] if items else []

    def fields(self, node: nodes.field_list, level: int) -> list[str]:
        """Write a field list (``:param x: ...``) as a list of ``**name**: body`` items.

        Args:
            node: The list.
            level: The section depth.

        Returns:
            The block.
        """
        items = []
        for item in node.children:
            name, body = item.next_node(nodes.field_name), item.next_node(nodes.field_body)
            label = f"**{self.inline.write(name).strip()}**" if name is not None else ""
            blocks = self.render(body.children, level) if body is not None else []
            items.append(prefixed("\n\n".join(inline_first(blocks, label)), "- ", "  "))
        return [joined(items)] if items else []

    def options(self, node: nodes.option_list, level: int) -> list[str]:
        """Write a command-line option list as a list of ``--opt: description`` items.

        Args:
            node: The list.
            level: The section depth.

        Returns:
            The block.
        """
        items = []
        for item in node.children:
            group, description = (
                item.next_node(nodes.option_group),
                item.next_node(nodes.description),
            )
            names = ", ".join(code_span(o.astext()) for o in group.children) if group else ""
            blocks = self.render(description.children, level) if description is not None else []
            items.append(prefixed("\n\n".join(inline_first(blocks, names)), "- ", "  "))
        return [joined(items)] if items else []
