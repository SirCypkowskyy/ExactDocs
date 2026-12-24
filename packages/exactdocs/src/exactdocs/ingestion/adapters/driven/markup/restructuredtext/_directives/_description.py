"""Object descriptions."""

from docutils import nodes
from docutils.parsers.rst import Directive

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._directives._options import (
    any_options,
)
from exactdocs.ingestion.constants._restructuredtext import _DESCRIPTIONS


class Description(Directive):
    """An object description (``.. class::``, ``.. py:function::``, ``.. autoclass::``...)."""

    optional_arguments = 1
    final_argument_whitespace = True
    option_spec = any_options
    has_content = True

    def run(self) -> list[nodes.Node]:
        """Show the signature as code, then the description.

        Returns:
            A container with the signature and the content.
        """
        word = _DESCRIPTIONS.get(self.name.rsplit(":", 1)[-1], "")
        box = nodes.container(classes=["description"])
        for signature in (self.arguments[0] if self.arguments else "").splitlines():
            if not signature.strip():
                continue
            shown = f"{word}{signature.strip()}" if word == "@" else f"{word} {signature.strip()}"
            code = nodes.literal("", shown.strip())
            box += nodes.paragraph("", "", nodes.strong("", "", code))
        self.state.nested_parse(self.content, self.content_offset, box)
        return [box]
