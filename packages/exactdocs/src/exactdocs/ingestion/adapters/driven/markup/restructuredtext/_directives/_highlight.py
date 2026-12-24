"""``highlight``."""

from docutils import nodes
from docutils.parsers.rst import Directive

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._code import code_language
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._directives._options import (
    any_options,
)
from exactdocs.ingestion.constants._restructuredtext import _HIGHLIGHT_ATTRIBUTE


class Highlight(Directive):
    """``highlight``: the language of the ``::`` blocks after it."""

    required_arguments = 1
    option_spec = any_options

    def run(self) -> list[nodes.Node]:
        """Leave a marker the writer reads in document order.

        Returns:
            An empty comment carrying the language.
        """
        marker = nodes.comment()
        marker[_HIGHLIGHT_ATTRIBUTE] = code_language(self.arguments[0])
        return [marker]
