"""Inspect names and documentation in Python syntax trees."""

import ast
from collections.abc import Iterator


def _name(node: ast.expr) -> str:
    """Last dotted component of a name, attribute or subscripted generic.

    Args:
        node: An annotation, base class or decorator expression.

    Returns:
        ``Final`` for ``typing.Final[int]``, ``BaseModel`` for ``pydantic.BaseModel`` and so on;
        an empty string for anything else.
    """
    match node:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
        case ast.Subscript(value=value) | ast.Call(func=value):
            return _name(value)
        case _:
            return ""


def _is_docstring(node: ast.stmt | None) -> bool:
    """Tell whether a statement is a bare string literal (an attribute docstring).

    Args:
        node: The statement after an assignment, or None at the end of a body.

    Returns:
        True when ``node`` is a string expression statement.
    """
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _followed_by_docstring(body: list[ast.stmt]) -> Iterator[tuple[ast.stmt, bool]]:
    """Pair each statement of a body with whether the next one is a docstring.

    Args:
        body: A module or class body.

    Yields:
        Each statement and True when an attribute docstring follows it.
    """
    for index, node in enumerate(body):
        following = body[index + 1] if index + 1 < len(body) else None
        yield node, _is_docstring(following)
