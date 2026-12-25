"""Directives that only wrap their content."""

from docutils import nodes
from docutils.parsers.rst import Directive

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._directives._options import (
    any_options,
)


class Content(Directive):
    """``only``, ``ifconfig``, ``container``...: the content, as if the directive were not there."""

    optional_arguments = 1
    final_argument_whitespace = True
    option_spec = any_options
    has_content = True

    def run(self) -> list[nodes.Node]:
        """Parse the content in place (a ``tab`` starts with its name in bold).

        Returns:
            The content's nodes.
        """
        box = nodes.container()
        if self.name == "tab" and self.arguments:
            box += nodes.paragraph("", "", nodes.strong(self.arguments[0], self.arguments[0]))
        self.state.nested_parse(self.content, self.content_offset, box)
        return [box]
