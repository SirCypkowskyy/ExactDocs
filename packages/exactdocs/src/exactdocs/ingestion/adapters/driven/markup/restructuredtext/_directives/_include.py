"""``include``."""

from docutils import nodes, statemachine
from docutils.parsers.rst import Directive

from exactdocs.ingestion.adapters.driven.markup._excerpts import clip
from exactdocs.ingestion.adapters.driven.markup._includes import include_path
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._code import (
    code_language,
    code_node,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._directives._options import (
    any_options,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._document import context_of
from exactdocs.ingestion.models import IncludeRefused


class Include(Directive):
    """``include``: the named file's text is read as if it were written here.

    Paths are relative to the article's folder (as in Sphinx, also inside an included file), or
    to the source root with a leading ``/``. ``:literal:`` and ``:code:`` include it as code;
    ``:start-line:``, ``:end-line:``, ``:start-after:`` and ``:end-before:`` cut it.
    """

    required_arguments = 1
    final_argument_whitespace = True
    option_spec = any_options

    def run(self) -> list[nodes.Node]:
        """Insert the file's lines into the input, or a code block for ``:literal:``/``:code:``.

        Returns:
            Nothing (the lines are parsed next), or the code block.
        """
        context = context_of(self.state.document)
        name = self.arguments[0].strip()
        offset = self.lineno - self.state_machine.input_offset - 1
        current = self.state_machine.input_lines.source(offset) or context.path
        path = None if name.startswith("<") else context.resolve(name)
        target = include_path(path, context.chain(current))
        if isinstance(target, IncludeRefused):
            context.notes.append(f"include {path or name}: {target.reason}")
            return []
        text = context.read(target, "include")
        if text is None:
            return []
        text = clip(text, self.options)
        if "literal" in self.options or "code" in self.options:
            return code_node(text, code_language(self.options.get("code")))
        context.parents[target] = current
        lines = statemachine.string2lines(text, 8, convert_whitespace=True)
        self.state_machine.insert_input(lines, target)
        return []
