"""Directives with nothing a reader needs."""

from docutils import nodes
from docutils.parsers.rst import Directive

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._directives._options import (
    any_options,
)


class Hidden(Directive):
    """``toctree``, ``index``...: nothing a reader needs; its content is not indexed."""

    optional_arguments = 1
    final_argument_whitespace = True
    option_spec = any_options
    has_content = True

    def run(self) -> list[nodes.Node]:
        """Drop the directive.

        Returns:
            Nothing.
        """
        return []
