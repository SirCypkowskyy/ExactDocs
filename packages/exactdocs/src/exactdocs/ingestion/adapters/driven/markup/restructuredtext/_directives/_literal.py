"""``literalinclude``."""

import posixpath

from docutils import nodes
from docutils.parsers.rst import Directive

from exactdocs.ingestion.adapters.driven.markup._excerpts import (
    clip,
    dedent_by,
    named_lines,
    python_object,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._code import (
    code_language,
    code_node,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._directives._options import (
    any_options,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._document import context_of
from exactdocs.ingestion.constants._restructuredtext import _EXTENSION_LANGUAGES


class LiteralInclude(Directive):
    """``literalinclude``: a file of the repository (or part of it) as a code block."""

    required_arguments = 1
    final_argument_whitespace = True
    option_spec = any_options

    def run(self) -> list[nodes.Node]:
        """Read the file and cut it as the options say.

        Returns:
            The code block, or nothing when the file could not be read.
        """
        context = context_of(self.state.document)
        name = self.arguments[0].strip()
        target = context.resolve(name)
        if target is None:
            context.notes.append(f"literalinclude {name}: not a path inside the repository")
            return []
        text = context.read(target, "literalinclude")
        if text is None:
            return []
        options = self.options
        if pyobject := options.get("pyobject"):
            text = python_object(text, pyobject.strip())
        if lines := options.get("lines"):
            text = named_lines(text, lines)
        text = clip(text, options)
        if dedent := options.get("dedent"):
            text = dedent_by(text, dedent)
        kept = (options.get("prepend"), text.rstrip("\n"), options.get("append"))
        text = "\n".join(part for part in kept if part is not None)
        if "language" in options:
            language = code_language(options.get("language"))
        else:
            language = _EXTENSION_LANGUAGES.get(posixpath.splitext(target)[1].lower(), "")
        return code_node(text, language, options.get("caption"))
