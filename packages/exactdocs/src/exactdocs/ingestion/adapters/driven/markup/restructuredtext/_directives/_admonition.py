"""Sphinx's own admonitions."""

from docutils import nodes
from docutils.parsers.rst import Directive

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._directives._options import (
    any_options,
)
from exactdocs.ingestion.constants._restructuredtext import _ADMONITION_TITLES


class Admonition(Directive):
    """Sphinx's admonitions with a title of their own (``seealso``, ``versionadded``...).

    docutils' own ``note``, ``warning``... are kept: they make the same nodes.
    """

    optional_arguments = 1
    final_argument_whitespace = True
    option_spec = any_options
    has_content = True

    def run(self) -> list[nodes.Node]:
        """Make an admonition titled as Sphinx titles it.

        Returns:
            The admonition.
        """
        title = _ADMONITION_TITLES[self.name]
        argument = self.arguments[0] if self.arguments else ""
        if "{}" in title:  # the version, then (maybe) the first paragraph
            version, *rest = argument.split(None, 1) or [""]
            argument = rest[0] if rest else ""
            title = title.format(version)
        box = nodes.admonition(classes=[self.name])
        box += nodes.title(title, title)
        if argument.strip():
            text, messages = self.state.inline_text(argument.strip(), self.lineno)
            box += nodes.paragraph(argument, "", *text)
            box += messages
        self.state.nested_parse(self.content, self.content_offset, box)
        return [box]
