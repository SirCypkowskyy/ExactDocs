"""Tuples of text constants anywhere in the workspace, for descriptions that join one.

A description written as ``f"Sort by one of {', '.join(SORT_FIELDS)}"`` lists the values of a
constant that usually lives in another module. The rule reads such a join as the constant's
values, each in code quotes, so the list counts as if it were written out. A constant is a
module-level tuple or list display bound to one name; a starred name in it
(``(*BASE, "owner")``) adds the values of that constant, and an item that is not a string adds
nothing. Constants are matched by their bare name, as aliases are. A name that two modules bind
to different displays is not read, and the module's own constant comes before the workspace's.

Known limits. Not read: a constant built by a call (``tuple(...)``, ``sorted(...)``), a set or
``frozenset``, a constant in a class body, and a join of anything but a bare name.
"""

import ast
from collections.abc import Iterable

from archcheck.source import Module


def _display(statement: ast.stmt) -> tuple[str, ast.Tuple | ast.List] | None:
    """Name and value of a module-level tuple or list display bound to one name.

    Args:
        statement: Any module-level statement.

    Returns:
        The name and the display for ``A = (...)`` and ``A: Final[...] = (...)``; None otherwise.
    """
    match statement:
        case ast.Assign(targets=[ast.Name(id=name)], value=ast.Tuple() | ast.List() as value):
            return name, value
        case ast.AnnAssign(target=ast.Name(id=name), value=ast.Tuple() | ast.List() as value):
            return name, value
        case _:
            return None


def text_tuples(modules: Iterable[Module]) -> dict[str, ast.expr]:
    """Tuple and list constants anywhere in the workspace, which a description may join.

    Args:
        modules: Every source module of the report.

    Returns:
        Bare constant name to its display, for each name that the workspace binds one way only.
    """
    found: dict[str, dict[str, ast.expr]] = {}
    for module in modules:
        for statement in module.tree.body:
            if display := _display(statement):
                found.setdefault(display[0], {})[ast.dump(display[1])] = display[1]
    return {name: next(iter(ways.values())) for name, ways in found.items() if len(ways) == 1}
