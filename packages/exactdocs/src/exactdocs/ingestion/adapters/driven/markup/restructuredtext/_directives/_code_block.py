"""``code-block`` and its other names."""

from docutils import nodes
from docutils.parsers.rst import Directive

from exactdocs.ingestion.adapters.driven.markup._excerpts import dedent_by
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._code import (
    code_language,
    code_node,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._directives._options import (
    any_options,
)
from exactdocs.ingestion.constants._restructuredtext import _DEFAULT_LANGUAGES


class CodeBlock(Directive):
    """``code-block`` / ``sourcecode`` / ``code`` / ``testcode``...: a code block."""

    optional_arguments = 1
    final_argument_whitespace = False
    option_spec = any_options
    has_content = True

    def run(self) -> list[nodes.Node]:
        """Turn the content into a code block in the argument's language.

        Returns:
            The nodes.
        """
        if self.arguments:
            language = code_language(self.arguments[0])
        else:
            language = _DEFAULT_LANGUAGES.get(self.name, "")
        text = "\n".join(self.content)
        if dedent := self.options.get("dedent"):
            text = dedent_by(text, dedent)
        return code_node(text, language, self.options.get("caption"))
