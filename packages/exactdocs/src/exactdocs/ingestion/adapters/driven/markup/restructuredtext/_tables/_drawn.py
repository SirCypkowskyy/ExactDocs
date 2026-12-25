"""Drawn tables (grid and simple ones), kept as text when they grow far beyond their source."""

from collections.abc import Callable, Sequence
from functools import wraps

from docutils import nodes
from docutils.parsers.rst import states

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._code import code_node
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._context import Context
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._document import context_of
from exactdocs.ingestion.constants._restructuredtext import (
    _CHARACTERS_READ_PER_COST,
    _EMPTY_CELL_COST,
    _USUAL_COLUMNS,
)

type Isolated = tuple[Sequence[str], list[nodes.Node], bool]
"""A drawn table's lines (none: not a table), docutils' messages, whether a blank line follows."""


def limit_drawn_tables() -> None:
    """Have docutils ask for the budget before it reads a drawn table (once per process).

    docutils finds its states in module globals, nested ones too, so they cannot be passed in.
    """
    for name in ("isolate_grid_table", "isolate_simple_table"):
        setattr(states.Body, name, _within_budget(getattr(states.Body, name)))


def _within_budget(isolate: Callable[[states.Body], Isolated]) -> Callable[[states.Body], Isolated]:
    """Wrap the docutils method that finds a drawn table's lines.

    Args:
        isolate: The method.

    Returns:
        The method, giving a table past the budget as a code block and no lines.
    """

    @wraps(isolate)
    def limited(state: states.Body) -> Isolated:
        """Find a drawn table's lines, unless it is past the budget.

        Args:
            state: The docutils state at the table's first line.

        Returns:
            What docutils' method gives, or the table as a code block and no lines.
        """
        block, messages, blank_finish = isolate(state)
        if not block or _fits(block, context_of(state.document)):
            return block, messages, blank_finish
        return [], [*messages, *code_node("\n".join(block), "rst")], blank_finish

    return limited


def _fits(block: Sequence[str], context: Context) -> bool:
    """Take what reading a drawn table costs beyond its text off the article's budget.

    Args:
        block: The table's lines.
        context: The conversion's context.

    Returns:
        Whether docutils may read it.
    """
    length = sum(map(len, block))
    columns = max(len(block[0].split()), *(line.count("+") for line in block))
    empty = max(len(block) * columns - length, 0)
    reads = max(columns - _USUAL_COLUMNS, 0) * length
    return context.spend(empty * _EMPTY_CELL_COST, "empty table cells") and context.spend(
        reads // _CHARACTERS_READ_PER_COST, "wide tables"
    )
