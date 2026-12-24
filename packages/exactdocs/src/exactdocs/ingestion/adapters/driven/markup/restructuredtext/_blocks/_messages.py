"""What docutils could not read, as Markdown."""

from dataclasses import dataclass

from docutils import nodes

from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    dedented,
    escape,
    fence,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._blocks._render import RenderAll
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._context import Context
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._document import parse
from exactdocs.ingestion.constants._restructuredtext import (
    _DIRECTIVE_START,
    _MAX_FRAGMENT_DEPTH,
    _OPTION_LINE,
    _UNKNOWN_DIRECTIVE,
    _UNKNOWN_ROLE,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageWriter:
    """Writes unknown directives from docutils' messages and collects the unknown names."""

    context: Context
    """The conversion's context."""
    render: RenderAll
    """Writes an unknown directive's content (``BlockWriter``)."""

    def write(self, node: nodes.system_message, level: int) -> list[str]:
        """Write what a docutils message stands for: an unknown directive's text, else nothing.

        An unknown role is collected here too (its text is written where it was used).

        Args:
            node: The message.
            level: The section depth.

        Returns:
            The unknown directive's argument and content, else nothing.
        """
        message = node.next_node(nodes.paragraph)
        said = message.astext() if message is not None else ""
        if role := _UNKNOWN_ROLE.match(said):
            self.context.unknown_roles.setdefault(role[1], None)
            return []
        directive = _UNKNOWN_DIRECTIVE.match(said)
        block = node.next_node(nodes.literal_block)
        if directive is None or block is None:
            return []
        self.context.unknown_directives.setdefault(directive[1], None)
        return self._unknown(block.astext(), level)

    def _unknown(self, text: str, level: int) -> list[str]:
        """Write an unknown directive: its argument as a paragraph, its content parsed again.

        Args:
            text: The directive's text, as docutils kept it.
            level: The section depth.

        Returns:
            The blocks.
        """
        lines = text.split("\n")
        start = _DIRECTIVE_START.match(lines[0])
        argument = start[1].strip() if start else ""
        rest = lines[1:]
        while rest and rest[0].strip() and not _OPTION_LINE.match(rest[0]):
            argument = f"{argument} {rest.pop(0).strip()}".strip()
        while rest and rest[0].strip() and _OPTION_LINE.match(rest[0]):
            rest.pop(0)
        content = "\n".join(dedented(rest)).strip("\n")
        blocks = [escape(argument)] if argument else []
        context = self.context
        if not content:
            return blocks
        if context.fragments >= _MAX_FRAGMENT_DEPTH:
            return [*blocks, fence(content, "rst")]
        context.fragments += 1
        try:
            fragment = parse(content, context)
        finally:
            context.fragments -= 1
        return [*blocks, *self.render(fragment.children, level)]
